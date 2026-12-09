#!/usr/bin/env python3
"""Подготовить или обновить локальный проект Ford Econoline."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory, mkdtemp
from urllib.request import urlopen
import venv
from zipfile import BadZipFile, ZipFile

from manuals import OWNER_URL


ROOT = Path(__file__).resolve().parents[1]
WORKSHOP = "2014 Ford E-350 Super Duty XLT, Van Passenger, 5.4L Eng VIN L"
UPSTREAM = "refs/remotes/origin/main"


def build_bulletins(root):
    subprocess.run(
        [sys.executable, root / "tools/manuals.py", "--db", root / ".local/bulletins.sqlite",
         "build", "--bulletins"],
        cwd=root, check=True,
    )


def install(root, archive):
    local = root / ".local"
    if (local / "manuals.sqlite").exists():
        raise ValueError("Индекс .local/manuals.sqlite уже существует. Для обновления используй команду update.")

    if archive is None:
        archive = local / "xlt.zip"
        if not archive.is_file():
            archive = Path.home() / "Downloads" / f"LEMON {WORKSHOP}.zip"
    archive = archive.expanduser().resolve()
    if not archive.is_file():
        raise ValueError(f"ZIP не найден: {archive}. Скачай архив XLT по ссылке из README.md. "
                         "Другой путь можно передать через --archive.")
    with ZipFile(archive) as source:
        if f"{WORKSHOP}/index.html" not in source.namelist():
            raise ValueError(f"Нужен оригинальный ZIP LEMON для {WORKSHOP}: {archive}")

    local.mkdir(exist_ok=True)
    owner = local / "2014-ESeries-Owner-Manual.pdf"
    if not owner.exists():
        print("Скачиваю руководство пользователя Ford.", flush=True)
        with TemporaryDirectory(dir=local) as folder:
            download = Path(folder) / owner.name
            with urlopen(OWNER_URL, timeout=30) as response, download.open("wb") as file:
                if response.read(5) != b"%PDF-":
                    raise ValueError("Ссылка Ford вернула файл другого формата. Сохрани PDF по инструкции в README.md.")
                file.write(b"%PDF-")
                shutil.copyfileobj(response, file)
            download.replace(owner)

    environment = local / "venv"
    python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.is_file():
        venv.EnvBuilder(with_pip=True).create(environment)
    subprocess.run([python, "-m", "pip", "install", "pypdfium2"], check=True)
    if not (local / "bulletins.sqlite").exists():
        build_bulletins(root)
    subprocess.run(
        [python, root / "tools/manuals.py", "build", "--archive", "XLT", archive,
         "--owner", owner, "--bulletins"],
        cwd=root, check=True,
    )
    print(f"Проект готов. Открой эту папку в Codex: {root}")


def git(root, *args):
    return subprocess.run(
        ["git", "-C", root, *args], check=True, stdout=subprocess.PIPE,
        encoding="utf-8",
    ).stdout.strip()


def update(root):
    if not (root / ".git").is_dir():
        raise ValueError("Запусти обновление из основной папки клона Git.")
    if git(root, "branch", "--show-current") != "main":
        raise ValueError("Для обновления нужна ветка main основной копии проекта.")
    changes = git(root, "status", "--porcelain", "--untracked-files=all")
    if changes:
        raise ValueError(f"Сначала сохрани локальные изменения по UPDATES.md:\n{changes}")

    git(root, "fetch", "origin")
    previous = git(root, "rev-parse", "HEAD")
    latest = git(root, "rev-parse", UPSTREAM)
    if previous == latest:
        print(f"Уже установлена последняя версия: {previous[:12]}")
        return
    if git(root, "rev-list", "--left-only", "--count", f"{previous}...{latest}") != "0":
        raise ValueError("Есть локальные коммиты, которых нет в origin/main. См. порядок сохранения в UPDATES.md.")

    backup = Path(mkdtemp(prefix=f"{root.name}-backup-", dir=root.parent)) / root.name
    print(f"Создаю резервную копию: {backup}", flush=True)
    shutil.copytree(root, backup, symlinks=True)
    print(git(root, "merge", "--ff-only", "--no-overwrite-ignore", "--no-autostash", latest), flush=True)
    try:
        build_bulletins(root)
    except subprocess.CalledProcessError as error:
        raise ValueError(f"Версия {latest[:12]} установлена. Для повторной сборки индекса см. UPDATES.md.") from error
    print(f"Установлена версия: {latest[:12]}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    setup = commands.add_parser("install", help="Собрать индексы для новой копии проекта")
    setup.add_argument("--archive", type=Path, help="Путь к скачанному ZIP LEMON XLT")
    commands.add_parser("update", help="Обновить текущую копию проекта и индекс бюллетеней")
    args = parser.parse_args()
    try:
        if args.command == "install":
            install(ROOT, args.archive)
        else:
            update(ROOT)
    except (OSError, ValueError, BadZipFile, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
