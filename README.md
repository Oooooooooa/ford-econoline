# Ford Econoline E‑350 4×4

![Ford Econoline E‑350 4×4 на лесной дороге](assets/ford-econoline-e350-4x4.png)

База знаний для владельца Ford Econoline E‑350 Super Duty Wagon 2014 года с двигателем 5.4L V8, коробкой 4R75E и полноприводной конверсией Quadvan № 4454. В проекте собрана документация для обслуживания, диагностики и подбора запчастей с учётом установленных узлов.

- [Карточка автомобиля](VEHICLE.md) содержит VIN, заводскую комплектацию, данные конверсии, ссылки на руководства Ford и каталоги запчастей.
- [Правила для Codex](AGENTS.md) описывают проверку применимости деталей, работу с руководствами, техническими бюллетенями и опытом владельцев.
- [Технические бюллетени Ford](data/ford-e350-2014-bulletins.csv) и [инструкция по локальному поиску](tools/README.md) помогают найти нужный раздел или документ.

## Подключить на другом компьютере

### Что скачать

- [ZIP LEMON — Ford E‑350 Super Duty XLT, пассажирский фургон, 5.4L, VIN L](https://lemon-manuals.la/bundle/Ford/2014/E-350%20Super%20Duty%20XLT%2C%20Van%20Passenger%2C%205.4L%20Eng%20VIN%20L/). Скачай архив в `Downloads` и оставь его в ZIP. Если появится CAPTCHA, пройди её в браузере.
- [Руководство пользователя Ford E‑Series 2014, PDF](https://www.fordservicecontent.com/Ford_Content/Catalog/owner_information/2014-ESeries-Owner-Manual-version-2_EN-US_10_2013.pdf). Команда скачивает PDF сама. Для ручной установки сохрани его в `.local/2014-ESeries-Owner-Manual.pdf` внутри проекта.

### Установка одной командой

Нужны Git и Python 3.9 или новее. Запусти в терминале macOS или Linux из папки, где будет лежать проект. В PowerShell 7 можно заменить `python3` на `py -3`.

```sh
git clone https://github.com/Oooooooooa/ford-econoline-e350-4x4.git && python3 ford-econoline-e350-4x4/tools/project.py install
```

Команда соберёт поиск по руководствам и бюллетеням. Если ZIP сохранён под другим именем или в другой папке, повтори только вторую часть команды, добавив `--archive "путь к ZIP"`. Затем выбери папку `ford-econoline-e350-4x4` как локальный проект в Codex. [Как открыть локальный проект в Codex](https://learn.chatgpt.com/training/codex-lab/index.html?step=project)

## Обновить существующий проект

Запусти в существующей папке проекта.

```sh
python3 tools/project.py update
```

Команда сохранит копию проекта и обновит бюллетени отдельно от руководств. Для локальных изменений и старых копий, в которых ещё нет `tools/project.py`, см. [порядок обновления](UPDATES.md).
