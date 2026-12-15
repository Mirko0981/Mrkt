
import os, hmac, hashlib, json, time, secrets
from urllib.parse import parse_qsl
from datetime import datetime, timezone
from typing import Optional
import httpx
from fastapi import FastAPI, HTTPException, Request, Depends, UploadFile, File
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

load_dotenv()
app=FastAPI(title="MRKT Market")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
os.makedirs("uploads",exist_ok=True)
app.mount("/static",StaticFiles(directory="static"),name="static")
app.mount("/uploads",StaticFiles(directory="uploads"),name="uploads")
client=None; db=None
BOT_TOKEN=os.getenv("BOT_TOKEN",""); SECRET=os.getenv("SECRET_KEY","change-this-secret")
ADMIN_IDS={x.strip() for x in os.getenv("ADMIN_IDS","").split(",") if x.strip()}
COMMISSION=float(os.getenv("COMMISSION_PERCENT","5"))
memory={"products":[],"orders":[],"users":[]}
def now(): return datetime.now(timezone.utc).isoformat()
def col(n): return getattr(db,n) if db is not None else None

@app.on_event("startup")
async def startup():
    global client,db
    uri=os.getenv("MONGO_URI","")
    if uri:
        try:
            client=AsyncIOMotorClient(uri,serverSelectionTimeoutMS=5000); db=client[os.getenv("MONGO_DB","mrkt_market")]
            await client.admin.command("ping")
        except Exception:
            db=None
    if BOT_TOKEN and os.getenv("PUBLIC_BASE_URL"):
        try: await telegram("setWebhook",{"url":os.getenv("PUBLIC_BASE_URL").rstrip("/")+"/telegram/webhook"})
        except Exception: pass
@app.on_event("shutdown")
async def shutdown():
    if client: client.close()

async def telegram(method,payload):
    if not BOT_TOKEN: return {}
    async with httpx.AsyncClient(timeout=15) as c:
        r=await c.post(f"https://api.telegram.org/bot{BOT_TOKEN}/{method}",json=payload)
        data=r.json()
        if not data.get("ok"): raise RuntimeError(data.get("description","Telegram API error"))
        return data.get("result",{})
async def docs(name,query=None,limit=200):
    c=col(name)
    if c is None: return [x for x in memory[name] if not query or all(x.get(k)==v for k,v in query.items())][:limit]
    arr=await c.find(query or {}).sort("created_at",-1).to_list(limit)
    for x in arr: x["id"]=str(x.pop("_id"))
    return arr
async def add(name,d):
    d["created_at"]=now(); c=col(name)
    if c is None: d["id"]=secrets.token_hex(12); memory[name].insert(0,d); return d
    r=await c.insert_one(d); d["id"]=str(r.inserted_id); return d
async def get_one(name,ident):
    c=col(name)
    if c is None: return next((x for x in memory[name] if x.get("id")==ident),None)
    from bson import ObjectId
    try: d=await c.find_one({"_id":ObjectId(ident)})
    except: return None
    if d: d["id"]=str(d.pop("_id"))
    return d
async def change(name,ident,fields):
    c=col(name)
    if c is None:
        d=await get_one(name,ident)
        if d: d.update(fields)
        return d
    from bson import ObjectId
    try: oid=ObjectId(ident)
    except: return None
    await c.update_one({"_id":oid},{"$set":fields})
    return await get_one(name,ident)

def verify_init(raw):
    if not BOT_TOKEN or not raw: return None
    vals=dict(parse_qsl(raw,keep_blank_values=True)); received=vals.pop("hash",None)
    if not received: return None
    check="\n".join(f"{k}={v}" for k,v in sorted(vals.items()))
    key=hmac.new(b"WebAppData",BOT_TOKEN.encode(),hashlib.sha256).digest()
    expected=hmac.new(key,check.encode(),hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected,received): return None
    try:
        if int(time.time())-int(vals.get("auth_date","0"))>86400: return None
        return json.loads(vals["user"])
    except: return None
async def user_required(req:Request):
    u=verify_init(req.headers.get("X-Telegram-Init-Data",""))
    if not u: raise HTTPException(401,"Mini App ichida Telegram orqali kiring")
    return u
def admin_required(req:Request):
    token=req.cookies.get("mrkt_admin")
    expected=hmac.new(SECRET.encode(),b"mrkt-admin",hashlib.sha256).hexdigest()
    if not token or not hmac.compare_digest(token,expected): raise HTTPException(401,"Admin login talab qilinadi")
    return True
def is_admin(u): return str(u.get("id")) in ADMIN_IDS
async def notify(chat,text):
    try: await telegram("sendMessage",{"chat_id":chat,"text":text})
    except Exception: pass

class ProductIn(BaseModel):
    title:str=Field(min_length=2,max_length=100)
    category:str
    description:str=""
    price:int=Field(gt=0)
    image:str=""
class OrderIn(BaseModel): product_id:str
class LoginIn(BaseModel): username:str; password:str

@app.get("/",response_class=HTMLResponse)
async def index(): return FileResponse("static/index.html")
@app.get("/admin",response_class=HTMLResponse)
async def admin_page(): return FileResponse("static/admin.html")
@app.get("/health")
async def health(): return {"ok":True,"database":"mongodb" if db is not None else "not_connected"}
@app.get("/api/config")
async def config():
    return {"payment_card":os.getenv("PAYMENT_CARD",""),"payment_owner":os.getenv("PAYMENT_OWNER",""),"payment_bank":os.getenv("PAYMENT_BANK",""),"commission_percent":COMMISSION,"currency":"UZS"}
@app.get("/api/products")
async def products(category:Optional[str]=None,q:Optional[str]=None):
    query={"status":"approved"}
    if category: query["category"]=category
    arr=await docs("products",query)
    if q: arr=[p for p in arr if q.lower() in (p.get("title","")+" "+p.get("description","")).lower()]
    return arr
@app.post("/api/products")
async def create_product(p:ProductIn,u=Depends(user_required)):
    d=p.model_dump(); d.update({"seller_id":str(u["id"]),"seller_name":u.get("first_name","Sotuvchi"),"status":"pending","active":True})
    return await add("products",d)
@app.post("/api/orders")
async def create_order(o:OrderIn,u=Depends(user_required)):
    p=await get_one("products",o.product_id)
    if not p or p.get("status")!="approved": raise HTTPException(404,"Mahsulot topilmadi")
    if str(p.get("seller_id"))==str(u["id"]): raise HTTPException(400,"O‘z mahsulotingizni sotib ololmaysiz")
    fee=round(p["price"]*COMMISSION/100)
    order=await add("orders",{"product_id":p["id"],"product_title":p["title"],"amount":p["price"],"commission":fee,"seller_amount":p["price"]-fee,"buyer_id":str(u["id"]),"buyer_name":u.get("first_name","Xaridor"),"seller_id":p["seller_id"],"seller_name":p.get("seller_name","Sotuvchi"),"status":"awaiting_payment","receipt":"","delivery_note":"","created_at":now()})
    return order
@app.post("/api/orders/{oid}/receipt")
async def upload_receipt(oid:str,req:Request,u=Depends(user_required)):
    order=await get_one("orders",oid)
    if not order or order["buyer_id"]!=str(u["id"]): raise HTTPException(404,"Buyurtma topilmadi")
    form=await req.form(); f=form.get("receipt")
    if not f or not hasattr(f,"read"): raise HTTPException(400,"Chek faylini tanlang")
    ext=os.path.splitext(f.filename or "")[1].lower()
    if ext not in (".jpg",".jpeg",".png",".webp",".pdf"): raise HTTPException(400,"JPG, PNG, WEBP yoki PDF yuboring")
    data=await f.read()
    if len(data)>5*1024*1024: raise HTTPException(400,"Fayl 5 MB dan oshmasin")
    name=secrets.token_hex(16)+ext
    with open("uploads/"+name,"wb") as out: out.write(data)
    await change("orders",oid,{"receipt":"/uploads/"+name,"status":"payment_review"})
    # Notify admins
    for aid in ADMIN_IDS: await notify(aid,f"MRKT: {order['product_title']} buyurtmasi uchun to‘lov cheki yuborildi. Buyurtma: {oid}")
    return {"ok":True,"message":"Chek admin tekshiruviga yuborildi"}
@app.get("/api/my/orders")
async def my_orders(u=Depends(user_required)):
    return [x for x in await docs("orders",None,500) if x.get("buyer_id")==str(u["id"]) or x.get("seller_id")==str(u["id"])]
@app.post("/telegram/webhook")
async def webhook(req:Request):
    update=await req.json(); msg=update.get("message") or update.get("edited_message")
    if not msg: return {"ok":True}
    chat=msg.get("chat",{}).get("id"); txt=msg.get("text","")
    if txt.startswith("/start"):
        url=os.getenv("PUBLIC_BASE_URL","").rstrip("/")
        if url:
            await telegram("sendMessage",{"chat_id":chat,"text":"MRKT Market — raqamli mahsulotlar bozori. Marketplace'ni ochish uchun tugmani bosing.","reply_markup":{"keyboard":[[{"text":"🛍 Marketplace","web_app":{"url":url}}]],"resize_keyboard":True}})
        else: await telegram("sendMessage",{"chat_id":chat,"text":"Bot sozlanmoqda. Keyinroq urinib ko‘ring."})
    elif txt=="/help":
        await telegram("sendMessage",{"chat_id":chat,"text":"Marketplace: mahsulot tanlang, buyurtma bering va karta orqali UZS to‘lov qiling. Chekni Mini App ichida yuboring."})
    return {"ok":True}
@app.post("/api/admin/login")
async def admin_login(d:LoginIn):
    if not hmac.compare_digest(d.username,os.getenv("ADMIN_USERNAME","admin")) or not hmac.compare_digest(d.password,os.getenv("ADMIN_PASSWORD","change-me")): raise HTTPException(401,"Login yoki parol xato")
    token=hmac.new(SECRET.encode(),b"mrkt-admin",hashlib.sha256).hexdigest()
    r=JSONResponse({"ok":True}); r.set_cookie("mrkt_admin",token,httponly=True,secure=True,samesite="lax"); return r
@app.post("/api/admin/logout")
async def admin_logout():
    r=JSONResponse({"ok":True}); r.delete_cookie("mrkt_admin"); return r
@app.get("/api/admin/overview")
async def overview(_=Depends(admin_required)):
    ps=await docs("products",None,2000); os_=await docs("orders",None,2000)
    return {"products":len(ps),"pending_products":sum(p["status"]=="pending" for p in ps),"orders":len(os_),"pending_orders":sum(o["status"] in ("awaiting_payment","payment_review") for o in os_),"sales_uzs":sum(o["amount"] for o in os_ if o["status"]=="completed")}
@app.get("/api/admin/products")
async def admin_products(_=Depends(admin_required)): return await docs("products",None,500)
@app.get("/api/admin/orders")
async def admin_orders(_=Depends(admin_required)): return await docs("orders",None,500)
@app.patch("/api/admin/products/{oid}/{status}")
async def moderate_product(oid:str,status:str,_=Depends(admin_required)):
    if status not in ("approved","rejected"): raise HTTPException(400,"Holat noto‘g‘ri")
    d=await change("products",oid,{"status":status})
    if not d: raise HTTPException(404,"Mahsulot yo‘q")
    return d
@app.patch("/api/admin/orders/{oid}/{status}")
async def moderate_order(oid:str,status:str,_=Depends(admin_required)):
    if status not in ("payment_confirmed","rejected","completed"): raise HTTPException(400,"Holat noto‘g‘ri")
    order=await get_one("orders",oid)
    if not order: raise HTTPException(404,"Buyurtma yo‘q")
    d=await change("orders",oid,{"status":status})
    if status=="payment_confirmed":
        await notify(order["seller_id"],f"MRKT: {order['product_title']} buyurtmasi to‘lovi tasdiqlandi. Mahsulotni xaridorga topshiring.")
        await notify(order["buyer_id"],f"MRKT: {order['product_title']} uchun to‘lov tasdiqlandi. Sotuvchi mahsulotni topshiradi.")
    if status=="completed":
        await notify(order["seller_id"],f"MRKT: Buyurtma yakunlandi. Sotuvchiga {order['seller_amount']} so‘m to‘lash uchun admin hisob-kitobni bajarsin.")
    return d
@app.patch("/api/orders/{oid}/delivered")
async def seller_delivered(oid:str,req:Request,u=Depends(user_required)):
    o=await get_one("orders",oid)
    if not o or o["seller_id"]!=str(u["id"]): raise HTTPException(404,"Buyurtma topilmadi")
    if o["status"]!="payment_confirmed": raise HTTPException(400,"To‘lov hali tasdiqlanmagan")
    body=await req.json()
    return await change("orders",oid,{"status":"delivered","delivery_note":str(body.get("note","Mahsulot topshirildi"))})
@app.patch("/api/orders/{oid}/received")
async def buyer_received(oid:str,u=Depends(user_required)):
    o=await get_one("orders",oid)
    if not o or o["buyer_id"]!=str(u["id"]): raise HTTPException(404,"Buyurtma topilmadi")
    if o["status"]!="delivered": raise HTTPException(400,"Sotuvchi hali topshirishni belgilamagan")
    d=await change("orders",oid,{"status":"completed"})
    await notify(o["seller_id"],f"MRKT: Xaridor mahsulotni qabul qildi. Sizga {o['seller_amount']} so‘m to‘lov admin tomonidan qo‘lda amalga oshiriladi.")
    return d
