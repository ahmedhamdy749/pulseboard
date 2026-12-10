# 1. استخدام صورة بايثون رسمية خفيفة المبنية على Debian Slim
FROM python:3.12-slim

# 2. منع بايثون من إنشاء ملفات .pyc وإخراج الـ logs فوراً في التيرمينال
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# 3. تحديد مجلد العمل الأساسي داخل الكونتينر
WORKDIR /app

# 4. تثبيت أدوات النظام الأساسية اللازمة لبعض الحزم
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# 5. نسخ ملف المكتبات وتثبيتها أولاً (للاستفادة من الكاش في Docker)
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt

# 6. نسخ باقي كود الباك إند إلى داخل الكونتينر
COPY . /app/

# 7. فتح البورت 8000 للتواصل مع الكونتينر
EXPOSE 8000