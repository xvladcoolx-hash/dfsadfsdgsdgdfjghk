"""
Telegram Spammer Pro - Core Module
Объединенный модуль со всей логикой
"""
import os
import json
import asyncio
import random
import sys
import python_socks
from telethon import TelegramClient, functions, types
from telethon.errors import (
    SessionPasswordNeededError, FloodWaitError, PeerFloodError,
    UsernameNotOccupiedError, UsernameInvalidError
)
from telethon.tl.functions.channels import JoinChannelRequest, CreateChannelRequest
from telethon.tl.functions.contacts import SearchRequest
from telethon.tl.types import Channel, Chat

# ==================== SETTINGS ====================
API_ID = 2040
API_HASH = 'b18441a1ff607e10a989891a5462e627'

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SESSIONS_DIR = os.path.join(BASE_DIR, 'sessions')
DATA_DIR = os.path.join(BASE_DIR, 'data')

DEFAULT_DELAYS = {
    'between_messages': "5",
    'between_users': "15",
    'spam_check_interval': 7,
    'typing_duration': "1-2"
}

os.makedirs(SESSIONS_DIR, exist_ok=True)
os.makedirs(DATA_DIR, exist_ok=True)

# ==================== UTILS ====================
def parse_delay_input(delay_str):
    if isinstance(delay_str, int):
        return delay_str
    if '-' in str(delay_str):
        try:
            min_d, max_d = map(int, delay_str.split('-'))
            return random.randint(min_d, max_d)
        except:
            return 5
    return int(delay_str) if str(delay_str).isdigit() else 5

async def input_with_timeout(prompt, timeout=120):
    print(prompt, end='', flush=True)
    try:
        return (await asyncio.wait_for(
            asyncio.get_event_loop().run_in_executor(None, sys.stdin.readline),
            timeout=timeout
        )).strip()
    except asyncio.TimeoutError:
        print("\n⏰ Таймаут!")
        return None


# ==================== TEMPLATE MANAGER ====================
class TemplateManager:
    def __init__(self):
        self.file_path = os.path.join(DATA_DIR, 'templates.json')
        if not os.path.exists(self.file_path):
            with open(self.file_path, 'w', encoding='utf-8') as f:
                json.dump({}, f)

    def load_templates(self):
        try:
            with open(self.file_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return {}

    def save_template(self, name, messages):
        templates = self.load_templates()
        templates[name] = messages
        with open(self.file_path, 'w', encoding='utf-8') as f:
            json.dump(templates, f, ensure_ascii=False, indent=4)

    def delete_template(self, name):
        templates = self.load_templates()
        if name in templates:
            del templates[name]
            with open(self.file_path, 'w', encoding='utf-8') as f:
                json.dump(templates, f, ensure_ascii=False, indent=4)
            return True
        return False

# ==================== SESSION MANAGER ====================
class SessionManager:
    def __init__(self):
        self.sessions_dir = SESSIONS_DIR
        self.proxies_file = os.path.join(SESSIONS_DIR, 'proxies.json')
        self.active_clients = {}
        if not os.path.exists(self.proxies_file):
            with open(self.proxies_file, 'w') as f:
                json.dump({}, f)

    def _load_proxies(self):
        try:
            with open(self.proxies_file, 'r') as f:
                return json.load(f)
        except:
            return {}

    def _save_proxy(self, name, config):
        proxies = self._load_proxies()
        proxies[name] = config
        with open(self.proxies_file, 'w') as f:
            json.dump(proxies, f, indent=4)

    def _get_proxy(self, name):
        data = self._load_proxies().get(name)
        if not data:
            return None
        p_type = python_socks.ProxyType.SOCKS5 if data['type'] == 'socks5' else python_socks.ProxyType.HTTP
        return {'proxy_type': p_type, 'addr': data['addr'], 'port': int(data['port']),
                'username': data.get('username'), 'password': data.get('password'), 'rdns': True}

    def list_sessions(self):
        if not os.path.exists(self.sessions_dir):
            return []
        return [f.replace('.session', '') for f in os.listdir(self.sessions_dir) 
                if f.endswith('.session') and not f.startswith('journal')]

    async def create_session(self, name, proxy_config=None):
        if proxy_config:
            self._save_proxy(name, proxy_config)
        client = TelegramClient(os.path.join(self.sessions_dir, name), API_ID, API_HASH,
                               proxy=self._get_proxy(name), device_model="Desktop",
                               system_version="Windows 10", app_version="1.0.0")
        try:
            await client.connect()
        except Exception as e:
            print(f"❌ Ошибка подключения: {e}")
            return None
        
        if not await client.is_user_authorized():
            phone = await input_with_timeout("📱 Номер телефона (+7...): ")
            if not phone:
                return None
            try:
                from rich.prompt import Confirm
                force_sms = Confirm.ask("[yellow]Отправить код по СМС?[/yellow]", default=False)
                await client.send_code_request(phone, force_sms=force_sms)
                code = await input_with_timeout("📲 Код из Telegram: ")
                if not code:
                    return None
                try:
                    await client.sign_in(phone=phone, code=code)
                except SessionPasswordNeededError:
                    pwd = await input_with_timeout("🔐 Облачный пароль (2FA): ")
                    await client.sign_in(password=pwd)
            except Exception as e:
                print(f"❌ Ошибка: {e}")
                return None
        self.active_clients[name] = client
        return client

    async def get_client(self, name):
        if name in self.active_clients and self.active_clients[name].is_connected():
            return self.active_clients[name]
        path = os.path.join(self.sessions_dir, name)
        if not os.path.exists(path + '.session'):
            print(f"❌ Сессия '{name}' не найдена!")
            return None
        client = TelegramClient(path, API_ID, API_HASH, proxy=self._get_proxy(name),
                               device_model="Desktop", system_version="Windows 10", app_version="1.0.0")
        try:
            await client.connect()
            self.active_clients[name] = client
        except Exception as e:
            print(f"❌ Ошибка подключения: {e}")
            return None
        if not await client.is_user_authorized():
            print(f"⚠️ Сессия '{name}' не авторизована!")
            return None
        return client

    def clear_sessions(self):
        count = 0
        for f in os.listdir(self.sessions_dir):
            if f.endswith('.session'):
                try:
                    os.remove(os.path.join(self.sessions_dir, f))
                    count += 1
                except:
                    pass
        return count


# ==================== CHAT PARSER ====================
class ChatParser:
    def __init__(self, client):
        self.client = client

    def _check_filters(self, user, filters):
        if not filters:
            return True
        if 'premium' in filters:
            is_prem = getattr(user, 'premium', False)
            if filters['premium'] and not is_prem:
                return False
            if not filters['premium'] and is_prem:
                return False
        if 'gender' in filters:
            name = (user.first_name or "").lower()
            is_f = name.endswith(('a', 'я'))
            if filters['gender'] == 'f' and not is_f:
                return False
            if filters['gender'] == 'm' and is_f:
                return False
        return True

    async def parse_chat(self, target, limit=None, filters=None):
        usernames = []
        if "t.me/" in target:
            target = target.split("t.me/")[-1].split("/")[0]
        if not target.startswith("@") and not target.startswith("+"):
            target = f"@{target}"
        print(f"🔄 Парсинг: {target}...")
        try:
            try:
                await self.client(JoinChannelRequest(target))
            except:
                pass
            async for user in self.client.iter_participants(target, limit=limit):
                if user.username and not user.bot and self._check_filters(user, filters):
                    usernames.append(f"@{user.username}")
        except Exception as e:
            print(f"⚠️ Ошибка: {e}, пробую из сообщений...")
            return await self._parse_messages(target, limit, filters)
        if not usernames:
            return await self._parse_messages(target, limit, filters)
        return usernames

    async def _parse_messages(self, chat, limit=None, filters=None):
        users = set()
        print("📨 Сканирую сообщения...")
        try:
            async for msg in self.client.iter_messages(chat, limit=15000):
                if limit and len(users) >= limit:
                    break
                if msg.sender and hasattr(msg.sender, 'username') and msg.sender.username:
                    if not msg.sender.bot and self._check_filters(msg.sender, filters):
                        users.add(f"@{msg.sender.username}")
                        print(f"\rНайдено: {len(users)}", end="")
            print()
        except Exception as e:
            print(f"❌ Ошибка: {e}")
        return list(users)

    async def create_storage_group(self, title):
        try:
            print(f"🔨 Создаю группу: user({title})...")
            result = await self.client(CreateChannelRequest(
                title=f"user({title})", about="Parsed users", megagroup=True))
            return result.chats[0]
        except Exception as e:
            print(f"❌ Ошибка: {e}")
            return None

    async def save_to_group(self, group, usernames):
        if not usernames or not group:
            return
        print(f"📤 Сохраняю {len(usernames)} юзеров...")
        for i in range(0, len(usernames), 45):
            try:
                await self.client.send_message(group, "\n".join(usernames[i:i+45]))
                await asyncio.sleep(1)
            except Exception as e:
                print(f"❌ Ошибка: {e}")
        print("✅ Готово!")

    async def search_chats(self, query, limit=10):
        print(f"🔍 Поиск: '{query}'...")
        results = []
        try:
            resp = await self.client(SearchRequest(q=query, limit=limit))
            for chat in resp.chats:
                if isinstance(chat, (Channel, Chat)) and hasattr(chat, 'username') and chat.username:
                    results.append({'title': chat.title, 'username': f"@{chat.username}",
                                   'participants': getattr(chat, 'participants_count', '?')})
        except Exception as e:
            print(f"❌ Ошибка: {e}")
        return results


# ==================== PREMIUM SEARCHER ====================
class PremiumSearcher:
    def __init__(self, client):
        self.client = client
        self.found = set()

    async def search_and_scrape(self, keywords, limit_per_chat=100):
        print(f"🚀 Поиск Premium по {len(keywords)} запросам...")
        for kw in keywords:
            print(f"\n🔍 '{kw}'...")
            try:
                result = await self.client(functions.contacts.SearchRequest(q=kw, limit=20))
                chats = list(result.chats)
                if len(chats) < 5:
                    try:
                        msg_res = await self.client(functions.messages.SearchGlobalRequest(
                            q=kw, filter=types.InputMessagesFilterEmpty(), min_date=None,
                            max_date=None, offset_rate=0, offset_peer=types.InputPeerEmpty(),
                            offset_id=0, limit=15))
                        for c in msg_res.chats:
                            if isinstance(c, (types.Chat, types.Channel)) and c.id not in [x.id for x in chats]:
                                chats.append(c)
                    except:
                        pass
                print(f"   Найдено {len(chats)} чатов")
                for chat in chats:
                    if isinstance(chat, (types.Chat, types.Channel)):
                        print(f"   📂 {getattr(chat, 'title', '?')}")
                        try:
                            cnt = 0
                            async for user in self.client.iter_participants(chat, limit=limit_per_chat):
                                if user.premium and not user.bot and user.username:
                                    if user.username not in self.found:
                                        self.found.add(user.username)
                                        cnt += 1
                                        print(f"      💎 @{user.username}")
                            if cnt:
                                print(f"      ✅ +{cnt} Premium")
                        except Exception as e:
                            print(f"      ⚠️ {e}")
            except Exception as e:
                print(f"❌ Ошибка: {e}")
        return list(self.found)

    async def save_to_file(self, filename="premium_users.txt"):
        if not self.found:
            print("⚠️ Нет пользователей")
            return
        with open(filename, 'a', encoding='utf-8') as f:
            for u in self.found:
                f.write(f"{u}\n")
        print(f"💾 Сохранено {len(self.found)} в '{filename}'")

# ==================== SPAMMER ====================
class Spammer:
    def __init__(self, client, delays):
        self.client = client
        self.delays = delays
        self.sent = 0
        self.failed = 0
        self.consecutive_fails = 0

    async def _typing(self, entity):
        dur = min(parse_delay_input(self.delays.get('typing_duration', "1-2")), 3)
        try:
            await self.client(functions.messages.SetTypingRequest(
                peer=entity, action=types.SendMessageTypingAction()))
            await asyncio.sleep(dur)
        except:
            pass

    async def spam_check(self):
        try:
            bot = await self.client.get_entity('@SpamBot')
            for attempt in range(3):
                if attempt > 0:
                    print(f"🔄 Попытка снятия блока #{attempt+1}...")
                    await asyncio.sleep(3)
                await self.client.send_message(bot, '/start')
                await asyncio.sleep(5)
                msgs = []
                async for m in self.client.iter_messages(bot, limit=3):
                    if m.sender_id == bot.id and m.text:
                        msgs.append(m.text)
                text = " ".join(msgs).lower()
                blocked = any(k in text for k in ['spam', 'block', 'ban', 'limit', 'спам', 'блок', 'ограничен'])
                if not blocked:
                    if attempt > 0:
                        print("✅ Блок снят!")
                    return True
                print(f"⚠️ Ограничения ({attempt+1}/3)")
            return False
        except Exception as e:
            print(f"⚠️ Ошибка проверки: {e}")
            return True

    async def send(self, entity, msg):
        for attempt in range(3):
            try:
                await self._typing(entity)
                await self.client.send_message(entity, msg)
                self.consecutive_fails = 0
                return True
            except FloodWaitError as e:
                print(f"⏳ FloodWait: {e.seconds}с")
                await asyncio.sleep(e.seconds)
            except PeerFloodError:
                print(f"❌ PeerFlood ({attempt+1}/3)")
                await self.spam_check()
                await asyncio.sleep(2)
            except Exception as e:
                print(f"❌ Ошибка: {e}")
                self.consecutive_fails += 1
                await asyncio.sleep(1)
        raise Exception("SPAM_BLOCK")

    async def forward(self, entity, msg_ids):
        for attempt in range(3):
            try:
                await self._typing(entity)
                await self.client.forward_messages(entity, msg_ids, from_peer='me')
                return True
            except FloodWaitError as e:
                await asyncio.sleep(e.seconds)
            except PeerFloodError:
                await self.spam_check()
                await asyncio.sleep(2)
            except Exception as e:
                print(f"❌ {e}")
                await asyncio.sleep(1)
        raise Exception("SPAM_BLOCK")

    async def run(self, usernames, templates=None, msg_ids=None, randomize=False):
        print(f"🚀 Рассылка на {len(usernames)} юзеров")
        for i, uname in enumerate(usernames):
            try:
                entity = await self.client.get_entity('me' if uname == 'me' else uname)
            except:
                print(f"⚠️ Не найден: {uname}")
                continue
            if (i + 1) % 7 == 0:
                print(f"🔎 Проверка спама (#{i+1})...")
                await self.spam_check()
            try:
                if templates:
                    msgs = random.choice(templates) if randomize else templates[0]
                    for msg in msgs:
                        await self.send(entity, msg)
                        self.sent += 1
                        print(f"✅ {uname}")
                        await asyncio.sleep(parse_delay_input(self.delays['between_messages']))
                if msg_ids:
                    await self.forward(entity, msg_ids)
                    self.sent += 1
                    print(f"✅ Переслано {uname}")
                if i < len(usernames) - 1:
                    delay = parse_delay_input(self.delays['between_users'])
                    print(f"⏳ Ждем {delay}с...")
                    await asyncio.sleep(delay)
            except Exception as e:
                if "SPAM_BLOCK" in str(e):
                    print("🚨 СПАМ-БЛОК! Стоп.")
                    break
                print(f"❌ {uname}: {e}")
        print(f"\n🏁 Готово. Отправлено: {self.sent}")
