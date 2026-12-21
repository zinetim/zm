# Kurikulum təlim platforması

## Lokal işə salmaq
```
pip install -r requirements.txt
python app.py
```
Sonra http://127.0.0.1:5000 ünvanını açın.
Standart admin: admin@kurikulum.az / admin12345 (ADMIN_EMAIL və ADMIN_PASSWORD env dəyişənləri ilə dəyişin).

## GitHub-a yükləmək
```
git init
git add .
git commit -m "ilk versiya"
git branch -M main
git remote add origin https://github.com/SIZIN-ADINIZ/kurikulum.git
git push -u origin main
```

## Render.com-da yerləşdirmək
1. render.com → New → Blueprint → GitHub reposunu seçin (render.yaml avtomatik web servis + PostgreSQL yaradır).
2. ADMIN_EMAIL və ADMIN_PASSWORD dəyərlərini daxil edin, Deploy edin.
3. Admin ilə daxil olun → Admin panel → İstifadəçilər: istifadəçi yaradın. İstifadəçi həmin email/şifrə ilə daxil olur.

## İmkanlar
- Yalnız admin istifadəçi yaradır (özünüz qeydiyyatdan keçə bilmirsiniz).
- Dərslər: mətn + YouTube video (link göstərilmir, yalnız pleyer).
- Testlər: 10-a qədər sual, düzgün cavab seçimi, ümumi və ya fərdi (seçilmiş istifadəçilər) təyinat.
- Reytinq (TOP 10) və istifadəçi nəticələri.
- Admin: aylıq statistika, cəhd sayı, orta bal, CSV hesabat.
- Hər istifadəçinin emaili səhifədə su nişanı (watermark) kimi görünür.

## Fayl strukturu
```
app.py                  # bütün marşrutlar, modellər, admin və istifadəçi məntiqi
templates/
  base.html             # ümumi tərtibat, menyu, su nişanı
  index.html            # istifadəçi əsas səhifəsi (dərslər, testlər, reytinq)
  login.html            # giriş
  lesson.html           # dərs + video pleyeri
  test.html             # testi həll etmə
  result.html           # nəticə
  admin/
    dashboard.html      # admin panel: statistika və aylıq hesabat
    users.html          # istifadəçilər siyahısı
    user_form.html      # istifadəçi yarat / redaktə et
    lessons.html        # dərslər siyahısı
    lesson_form.html    # dərs yarat / redaktə et
    tests.html          # testlər siyahısı
    test_form.html      # test, suallar, ümumi/fərdi təyinat
static/
  css/style.css         # dizayn
  js/app.js             # ekran görüntüsü/kopyalama qorunması
  js/video.js           # video pleyeri yüklənməsi
```
