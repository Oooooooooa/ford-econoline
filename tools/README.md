# Поиск по документации Ford E‑350

Поиск работает на Python 3.9+ со встроенным SQLite FTS5. Все команды запускаются из корня проекта. База `.local/manuals.sqlite`, PDF, исходные HTML и архивы хранятся локально.

```sh
python3 tools/manuals.py search 'P0302' --trim XLT --limit 3
python3 tools/manuals.py search '4R75E' --trim XLT
python3 tools/manuals.py search 'oil filter FL-820-S' --owner
python3 tools/manuals.py search 'P0733' --bulletins
```

Без фильтра поиск идёт по всем загруженным источникам. `--trim XLT` ищет по сервисному руководству, `--owner` по руководству пользователя, `--bulletins` по списку бюллетеней. Выдача включает название, ссылку на оригинал и найденный фрагмент. Для руководства пользователя поле `pdf_page` содержит физический номер страницы PDF, включая обложку. Поиск использует все слова запроса. Для вопроса по-русски подбери английские названия узла или введи точный код DTC.

## Сборка индекса

Открой руководство XLT по ссылке в [карточке автомобиля](../README.md#руководство-по-ремонту) и скачай архив через **Download .zip for offline use**. `build` пересобирает базу из указанных входных файлов. Архив читается на месте без распаковки.

```sh
python3 tools/manuals.py build --archive XLT .local/xlt.zip
```

Если доступно только оглавление, открой **Repair and Diagnosis, all links on one page**, сохрани страницу как HTML и собери индекс названий и ссылок.

```sh
python3 tools/manuals.py build --toc XLT .local/xlt.html
```

В статистике `sections` — количество уникальных путей, `full_text_sections` — количество путей с текстом из архива. Нумерованные HTML-файлы LEMON сопоставляются с оглавлением по цепочке разделов. В оригинале сверяй применимость, предупреждения, шаги диагностики, таблицы и схемы. Надписи на изображениях в текстовый поиск не входят.

### Руководство пользователя Ford

Сохрани [оригинальный PDF Ford](../README.md#руководство-пользователя) в `.local/2014-ESeries-Owner-Manual.pdf`. Для извлечения текста из PDF нужен `pypdfium2`. Поиск по готовому индексу работает встроенными средствами Python.

```sh
python3 -m venv .local/venv
.local/venv/bin/python -m pip install pypdfium2
.local/venv/bin/python tools/manuals.py build --archive XLT .local/xlt.zip \
  --owner .local/2014-ESeries-Owner-Manual.pdf --bulletins
```

Передавай все нужные входы при пересборке общего индекса. В статистике `owner_pages` учитывает все физические страницы PDF. Текст на схемах и других изображениях сверяй по оригиналу.

## Технические бюллетени Ford

[Список для Ford E‑350 2014](../data/ford-e350-2014-bulletins.csv) собран 9 декабря 2026 года. Из выгрузок NHTSA Manufacturer Communications за 2010–2026 годы отобраны строки с модельным годом `2014`, маркой `FORD` и обозначениями `E-350`, `E-SERIES` или `ECONOLINE`. Строки повторяются по категориям узлов, поэтому в списке оставлена одна строка на ID NHTSA. Для Ford 16-0032 и 16-0057 сохранены по два ID, которые ведут к одному и тому же документу Ford. Отдельно подписаны программа Ford 19B40 и уведомление поставщика Dorman. [Выгрузки NHTSA](https://www.nhtsa.gov/nhtsa-datasets-and-apis#manufacturer-communications)

Два бюллетеня добавлены после проверки документов Ford. 14-0037 относится к навигации и найден при сверке с разделом технических бюллетеней LEMON. Для пассажирской ветки XLT этот раздел ссылается на **Base, Chassis 5.4L**. Проверяй применимость каждого указания из той ветки по оригиналу. 15-0179 относится к 4R75E и найден по ссылке на заменённый номер в бюллетене 16-0032. [Ford 14-0037](https://www.fordservicecontent.com/Ford_Content/pubs/content/~WT/~MUS~LEN/3095/tsb14-0037.pdf) · [Ford 15-0179](https://static.nhtsa.gov/odi/tsbs/2015/SB-10074753-7690.pdf#page=22)

Список можно искать сразу после клонирования, без загрузки руководств. Чтобы собрать отдельную базу и сохранить имеющийся общий индекс, укажи другой путь в `--db`.

```sh
python3 tools/manuals.py --db .local/bulletins.sqlite build --bulletins
python3 tools/manuals.py --db .local/bulletins.sqlite search '16-0032' --bulletins
python3 tools/manuals.py --db .local/bulletins.sqlite search '4R75E slippage' --bulletins
```

Индекс включает номера Ford и NHTSA, узлы, даты, симптомы, коды DTC из кратких описаний и примечания к комплектации. Для полного текста открой PDF из выдачи. Даты для записей из выгрузки взяты из поля `MFR Communication Date` в NHTSA. При расхождении дат сверяйся с оригиналом документа. [Схема полей NHTSA](https://static.nhtsa.gov/odi/ffdd/tsbs/TSBS.txt)

1. Начни со списка проекта и раздела **Manufacturer Communications** на странице NHTSA по модели. Для поиска по другой комплектации, например переднему мосту от Ford F‑350 2014 после конверсии Quadvan, открой страницу автомобиля-донора. [NHTSA для E‑350 2014](https://www.nhtsa.gov/vehicle/2014/FORD/E-350)
2. Открой найденный документ. Сверь описанный симптом и DTC, двигатель, коробку, кузов, оснащение и ограничения по дате сборки или VIN. Например, TSB 16-0032 охватывает E‑350 2013–2014 с 4R75E и описывает гул, скрежет, пробуксовку или пропадание заднего хода при неисправности планетарного ряда. Ограничения процедуры и проверку металлических частиц в поддоне смотри в самом бюллетене. [TSB 16-0032](https://static.nhtsa.gov/odi/tsbs/2016/SB-10075262-5448.pdf)
3. Проверь актуальность редакции и замену старых номеров через Ford Motorcraft Service. Если документ или сервисная программа ограничены VIN, запроси проверку у дилера Ford через OASIS. Открытые отзывы проверяй отдельно в поиске по VIN. [Ford Motorcraft Service](https://www.motorcraftservice.com/Home/Index) · [Поиск открытых отзывов NHTSA](https://www.nhtsa.gov/recalls)
