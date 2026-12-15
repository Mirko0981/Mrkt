# MRKT Market V2

## Hozirgi funksiyalar
- Telegram bot `/start` orqali Mini App ochuvchi klaviatura beradi.
- Telegram Mini App initData tekshiruvi (BOT_TOKEN talab qilinadi).
- Tashqi marketplace sahifasi va alohida web admin (`/admin`).
- O‘zbekcha, UZS narxlari, Gifts/Stars/Premium/o‘yin donatlari kategoriyalari.
- Sotuvchi mahsulot joylaydi; admin tasdiqlaydi.
- Xaridor buyurtma beradi, karta ma’lumoti ko‘rsatiladi va chek yuboradi.
- Admin chekni ko‘rib, to‘lovni tasdiqlaydi.
- Sotuvchi topshirganini belgilaydi; xaridor qabul qilganini tasdiqlaydi.
- Admin sotuvchiga hisoblangan summani bank orqali qo‘lda o‘tkazadi.
- 5% standart komissiya, ENV orqali o‘zgartiriladi.

## Render
Build: `pip install -r requirements.txt`
Start: `uvicorn main:app --host 0.0.0.0 --port $PORT`

ENV qiymatlarini `.env.example` dan ko‘chirib Render > Environment ga kiriting.
`PUBLIC_BASE_URL` — deploy qilingandan keyingi Render HTTPS URL.
BotFather'dan token oling, `BOT_TOKEN` ga joylang.
`ADMIN_IDS` ga admin Telegram raqamini kiriting (bir nechta bo‘lsa vergul bilan).
Karta ma’lumotlarini faqat `PAYMENT_CARD`, `PAYMENT_OWNER`, `PAYMENT_BANK` ENV orqali belgilang.
`MONGO_URI` va `MONGO_DB` to‘g‘ri bo‘lishi shart: Mongo ulanmasa ma’lumotlar vaqtinchalik xotirada qoladi va restartda yo‘qoladi.

Deploydan so‘ng botga `/start` yuboring. Webhook startup'da avtomatik o‘rnatiladi.
Admin: `https://YOUR-RENDER-URL/admin`

## Muhim cheklovlar / productiondan oldin
Bu MVP — real pulni avtomatik qabul qilmaydi va avtomatik payout qilmaydi. Xaridor pulni ko‘rsatilgan karta hisobiga mustaqil o‘tkazadi; admin bank ilovasida tushumni tekshiradi. Admin sotuvchiga uning ulushini qo‘lda o‘tkazadi. Marketplace escrow/custody sifatida pulni o‘zi ushlab turmaydi.
Hozirgi MVP'da dispute/refund, sotuvchi KYC, webhook secret validation, CSRF himoyasi, rate limiting, receipt private storage, to‘liq order ownership/status audit, persistent file storage va role-based multiple admins production darajasida to‘liq emas. Haqiqiy mijozlar va pul bilan ishga tushirishdan oldin bularni qo‘shish hamda mahalliy qonunchilik/to‘lov provayderi talablarini tekshirish kerak.
Admin panelda sotuvchiga to‘lov tugmasi eslatma beradi; pul o‘tkazmasini admin bank orqali o‘zi bajaradi va tashqi hisobda qayd qiladi.
