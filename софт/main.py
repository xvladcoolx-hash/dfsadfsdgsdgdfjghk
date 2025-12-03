import asyncio
import os
import sys
import argparse
from core import (
    DEFAULT_DELAYS, DATA_DIR, SessionManager, TemplateManager,
    Spammer, ChatParser, PremiumSearcher
)
from ui.console import ConsoleUI

async def main():
    parser = argparse.ArgumentParser(description="Telegram Spammer Pro")
    parser.add_argument("--add-account", help="Добавить аккаунт")
    parser.add_argument("--spam", action="store_true", help="Запустить рассылку")
    parser.add_argument("--session", help="Имя сессии")
    parser.add_argument("--users", help="Файл с юзернеймами")
    parser.add_argument("--messages", help="Файл с сообщениями")
    parser.add_argument("--delay-msg", help="Задержка между сообщениями")
    args = parser.parse_args()

    ui = ConsoleUI()
    session_manager = SessionManager()
    template_manager = TemplateManager()
    
    # Создаем файлы данных если нет
    if not os.path.exists(os.path.join(DATA_DIR, 'usernames.txt')):
        with open(os.path.join(DATA_DIR, 'usernames.txt'), 'w') as f:
            f.write("me\n")
    if not os.path.exists(os.path.join(DATA_DIR, 'messages.txt')):
        with open(os.path.join(DATA_DIR, 'messages.txt'), 'w', encoding='utf-8') as f:
            f.write("Привет! Тестовое сообщение.\n")

    # CLI режим
    if args.add_account:
        await session_manager.create_session(args.add_account)
        ui.show_success(f"Аккаунт {args.add_account} добавлен!")
        return

    if args.spam:
        if not args.session:
            ui.show_error("Укажите --session!")
            return
        client = await session_manager.get_client(args.session)
        if not client:
            return
        u_file = args.users or 'usernames.txt'
        m_file = args.messages or 'messages.txt'
        if args.delay_msg:
            DEFAULT_DELAYS['between_messages'] = args.delay_msg
        try:
            u_path = u_file if os.path.exists(u_file) else os.path.join(DATA_DIR, u_file)
            m_path = m_file if os.path.exists(m_file) else os.path.join(DATA_DIR, m_file)
            with open(u_path, 'r') as f:
                usernames = [l.strip() for l in f if l.strip()]
            with open(m_path, 'r', encoding='utf-8') as f:
                messages = [l.strip() for l in f if l.strip()]
            spammer = Spammer(client, DEFAULT_DELAYS)
            await spammer.run(usernames, [[m] for m in messages])
        except FileNotFoundError:
            ui.show_error(f"Файлы не найдены")
        return

    ui.clear_screen()
    ui.print_header(animate=True)

    while True:
        choice = ui.show_menu()

        if choice == "1":  # Добавить аккаунт
            name = input("Имя сессии: ")
            proxy = ui.get_proxy_details()
            if await session_manager.create_session(name, proxy):
                ui.show_success("Сессия создана!")
            else:
                ui.show_error("Ошибка создания сессии")
            ui.pause()

        elif choice == "2":  # Список сессий
            sessions = session_manager.list_sessions()
            if ui.show_sessions(sessions):
                count = session_manager.clear_sessions()
                ui.show_success(f"Удалено: {count}")
            ui.pause()

        elif choice == "3":  # Рассылка
            sessions = session_manager.list_sessions()
            if not sessions:
                ui.show_error("Нет сессий!")
                ui.pause()
                continue
            ui.show_sessions(sessions)
            session_name = input("Сессия: ")
            client = await session_manager.get_client(session_name)
            if not client:
                ui.pause()
                continue
            config = ui.get_campaign_config()
            
            # Цели
            usernames = []
            if config['targets']['type'] == 'file':
                path = config['targets']['path']
                full = path if os.path.exists(path) else os.path.join(DATA_DIR, path)
                try:
                    with open(full, 'r') as f:
                        usernames = [l.strip() for l in f if l.strip()]
                except:
                    ui.show_error("Файл не найден")
                    ui.pause()
                    continue
            else:
                usernames = config['targets']['data']
            if not usernames:
                ui.show_error("Нет целей!")
                ui.pause()
                continue

            # Шаблоны
            templates = []
            msg_ids = []
            if config['messages']['type'] != 'skip':
                if config['messages']['type'] == 'file':
                    path = config['messages']['path']
                    full = path if os.path.exists(path) else os.path.join(DATA_DIR, path)
                    try:
                        with open(full, 'r', encoding='utf-8') as f:
                            templates = [[l.strip()] for l in f if l.strip()]
                    except:
                        ui.show_error("Файл не найден")
                        ui.pause()
                        continue
                elif config['messages']['type'] == 'saved':
                    saved = template_manager.load_templates()
                    if not saved:
                        ui.show_error("Нет шаблонов!")
                        ui.pause()
                        continue
                    templates = list(saved.values())
                else:
                    templates = config['messages']['data']

            # Пересылка
            if config['forward']['enabled']:
                count = config['forward']['count']
                history = await client.get_messages('me', limit=count)
                msg_ids = [m.id for m in history]
                if not msg_ids:
                    ui.show_error("Нет сообщений в Избранном!")
                    ui.pause()
                    continue

            if not templates and not msg_ids:
                ui.show_error("Нет сообщений!")
                ui.pause()
                continue

            spammer = Spammer(client, DEFAULT_DELAYS)
            randomize = config['strategy'] == 'random'
            if config['strategy'] == 'specific' and len(templates) > 1:
                idx = ui.select_template(templates)
                templates = [templates[idx]]
            await spammer.run(usernames, templates, msg_ids, randomize)
            ui.pause()

        elif choice == "4":  # Настройки
            print("Настройки задержек в файле core.py (DEFAULT_DELAYS)")
            ui.pause()

        elif choice in ["5", "6"]:  # Парсер
            sessions = session_manager.list_sessions()
            if not sessions:
                ui.show_error("Нет сессий!")
                ui.pause()
                continue
            if choice == "5":
                session_name = sessions[0]
                ui.show_success(f"Авто: {session_name}")
            else:
                ui.show_sessions(sessions)
                session_name = input("Сессия: ")
            client = await session_manager.get_client(session_name)
            if not client:
                ui.pause()
                continue
            target, limit, filters = ui.get_parser_settings()
            parser = ChatParser(client)
            usernames = await parser.parse_chat(target, limit, filters)
            if usernames:
                title = target.split('/')[-1].replace('@', '')
                group = await parser.create_storage_group(title)
                if group:
                    await parser.save_to_group(group, usernames)
                    ui.show_success(f"Собрано {len(usernames)} юзеров")
                else:
                    ui.show_error("Не удалось создать группу")
            else:
                ui.show_error("Список пуст")
            ui.pause()

        elif choice == "7":  # Поиск чатов
            sessions = session_manager.list_sessions()
            if not sessions:
                ui.show_error("Нет сессий!")
                ui.pause()
                continue
            client = await session_manager.get_client(sessions[0])
            if not client:
                ui.pause()
                continue
            query = ui.get_search_query()
            parser = ChatParser(client)
            results = await parser.search_chats(query)
            ui.show_search_results(results)
            ui.pause()

        elif choice == "8":  # Шаблоны
            while True:
                ui.clear_screen()
                templates = template_manager.load_templates()
                action = ui.show_template_manager(templates)
                if action == "1":
                    name, msgs = ui.get_new_template_input()
                    if name and msgs:
                        template_manager.save_template(name, msgs)
                        ui.show_success(f"'{name}' сохранен!")
                    ui.pause()
                elif action == "2":
                    name = ui.get_template_to_delete(templates)
                    if template_manager.delete_template(name):
                        ui.show_success(f"'{name}' удален!")
                    else:
                        ui.show_error("Не найден")
                    ui.pause()
                elif action == "0":
                    break

        elif choice == "9":  # Premium парсер
            sessions = session_manager.list_sessions()
            if not sessions:
                ui.show_error("Нет сессий!")
                ui.pause()
                continue
            ui.show_sessions(sessions)
            session_name = input("Сессия: ")
            client = await session_manager.get_client(session_name)
            if not client:
                ui.pause()
                continue
            keywords = ui.get_premium_search_settings()
            if keywords:
                searcher = PremiumSearcher(client)
                await searcher.search_and_scrape(keywords)
                await searcher.save_to_file()
            ui.pause()

        elif choice == "0":
            ui.clear_screen()
            sys.exit()

        ui.print_header(animate=False)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nВыход...")
