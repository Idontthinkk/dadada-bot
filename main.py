import discord
from discord.ext import commands, tasks
from discord import app_commands
import os
import datetime
import asyncio
import aiohttp
import re
import random
import sqlite3
from dotenv import load_dotenv
import database as db

load_dotenv()

TOKEN = os.getenv('DISCORD_TOKEN')
FIREBASE_URL = "https://ssrpbot-2ac7b-default-rtdb.firebaseio.com" 

VERIFY_CHANNEL_ID = 1569796058413015090 

KAP_GUILD_ID = 1294612883304353812
MAIN_GUILD_ID = 1292881174443720767
KAP_FORUM_ID = 1566139891258097664
CHSP_FORUM_ID = 1568020029117562900
SUSPECTS_CHANNEL_ID = 1585035698875007026
APPEAL_LINK = "https://discord.gg/QUUVRgMqMN"

KAP_OBJ = discord.Object(id=KAP_GUILD_ID)
MAIN_OBJ = discord.Object(id=MAIN_GUILD_ID)

CREATOR_ID = 939996361712074832
OCHS_ROLE_1 = 1360357746972819476
OCHS_ROLE_2 = 1358192820900466932

VERIFY_ROLE_ID = 1569799728210772059 
UNREGISTERED_ROLE_ID = 1511000147969048699
ROBLOX_PLACE_LINK = "https://www.roblox.com/games/86704551294131/1979"

MAIN_MENU_IMAGE = "https://media.discordapp.net/attachments/1511004157535060058/1565492447872557128/image.png?ex=6af44335&is=6af2f1b5&hm=e4183d233b4e591df5a245feebbb017c5d229167bd9ad79ac337fb613cf06f86&=&format=webp&quality=lossless&width=1593&height=856"

GUILDS = {
    1294612883304353812: "КАП",
    1555942702972014683: "Школа КГБ",
    1252308402722574416: "АэрофлоТ",
    1294972362197958656: "пожарка",
    1463920187790201047: "МВД",
    1161675556681678960: "КГБ",
    1479813733000675515: "прокуратура",
    1518322515364024340: "армия",
    1518921136111485070: "ВВС",
    1520059386976796873: "МГК",
    1561746093711302687: "горсовет",
    1552000142570426428: "уличная группировка",
    1548348491150131200: "вторая уличная группировка",
    1519275056809775146: "флот ВМФ",
    1240435014257348649: "ЦК КПСС",
    1292881174443720767: "основной сервер"
}

intents = discord.Intents.default()
intents.members = True
intents.message_content = True

# =====================================================================
# КНОПКИ И GUI
# =====================================================================
class DynamicLeaveButton(discord.ui.DynamicItem[discord.ui.Button], template=r'check_leave:(?P<group_id>\d+)'):
    def __init__(self, group_id: int):
        self.group_id = group_id
        super().__init__(
            discord.ui.Button(
                label="Я вышел",
                style=discord.ButtonStyle.success,
                custom_id=f"check_leave:{group_id}"
            )
        )

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match: re.Match[str]):
        group_id = int(match['group_id'])
        return cls(group_id)

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        roblox_id = db.check_link(interaction.user.id)
        if not roblox_id:
            return await interaction.followup.send("❌ Вы не верифицированы.", ephemeral=True)
        
        g_info = db.get_chsp_group_by_id(self.group_id)
        group_name = g_info[0] if g_info else f"ID {self.group_id}"
        
        user_groups = await get_user_roblox_groups(roblox_id)
        if user_groups is None:
            return await interaction.followup.send("⚠️ Roblox API временно не отвечает, попробуйте нажать через 10 секунд.", ephemeral=True)

        if self.group_id in user_groups:
            await interaction.followup.send(f"❌ **Вы все еще в группе {group_name}!**", ephemeral=True)
        else:
            db.remove_pending_chsp(interaction.user.id, self.group_id)
            db.add_strike(interaction.user.id)
            await remove_suspect_entry(interaction.user.id)
            await interaction.followup.send(f"✅ **Спасибо! Вы вышли из {group_name}.**", ephemeral=True)
            self.item.disabled = True
            try:
                await interaction.message.edit(view=self.view)
            except:
                pass

class CheckGroupView(discord.ui.View):
    def __init__(self, group_id: int):
        super().__init__(timeout=None)
        self.add_item(DynamicLeaveButton(group_id))

class VerifyStartView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Пройти верификацию", style=discord.ButtonStyle.success, custom_id="btn_start_verify")
    async def start_verify(self, interaction: discord.Interaction, button: discord.ui.Button):
        if db.check_link(interaction.user.id):
            guild = bot.get_guild(MAIN_GUILD_ID)
            member = guild.get_member(interaction.user.id) if guild else None
            if member:
                role_verify = guild.get_role(VERIFY_ROLE_ID)
                role_unreg = guild.get_role(UNREGISTERED_ROLE_ID)
                if role_verify and role_verify not in member.roles:
                    await member.add_roles(role_verify)
                if role_unreg and role_unreg in member.roles:
                    await member.remove_roles(role_unreg)
            return await interaction.response.send_message("✅ Вы уже верифицированы! Роль выдана.", ephemeral=True)

        code = f"SSRP-{random.randint(10000, 99999)}"
        await push_code_to_firebase(code, interaction.user.id)
        
        view = discord.ui.View()
        view.add_item(discord.ui.Button(label="Перейти в плейс", style=discord.ButtonStyle.link, url=ROBLOX_PLACE_LINK))
        
        embed = discord.Embed(
            title="Инструкция по верификации",
            description=f"1. Ваш код: **`{code}`**\n"
                        f"2. Нажмите кнопку ниже, чтобы зайти в плейс.\n"
                        f"3. Введите этот код в игре.\n\n"
                        f"*Код действует 10 минут.*",
            color=discord.Color.blue()
        )
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

# =====================================================================
# БОТ
# =====================================================================
class MyBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=intents)
        self._startup_done = False

    async def setup_hook(self):
        db.init_db()
        self.add_view(VerifyStartView())
        self.add_dynamic_items(DynamicLeaveButton)
        
        for g_id in [MAIN_GUILD_ID, KAP_GUILD_ID]:
            try:
                g_obj = discord.Object(id=g_id)
                self.tree.clear_commands(guild=g_obj)
                await self.tree.sync(guild=g_obj)
            except Exception as e:
                print(f"[!] Ошибка очистки дублей на сервере {g_id}: {e}")

        await self.tree.sync()
        print("[+] Команды синхронизированы глобально (дубликаты очищены).")

    async def on_ready(self):
        if self._startup_done:
            return
        self._startup_done = True
        print(f'[+] Бот запущен как {self.user}')
        
        if VERIFY_CHANNEL_ID != 0:
            channel = self.get_channel(VERIFY_CHANNEL_ID)
            if channel:
                found_panel = False
                async for msg in channel.history(limit=20):
                    if msg.author == self.user and msg.embeds and msg.components:
                        found_panel = True
                        break
                
                if not found_panel:
                    embed = discord.Embed(
                        title="Верификация аккаунта",
                        description="Нажмите на кнопку ниже, чтобы привязать аккаунт Roblox к вашему Discord.\n\n*Безопасно: мы не запрашиваем данные вашего аккаунта, вы просто зайдете в плейс.*",
                        color=discord.Color.blue()
                    )
                    embed.set_image(url=MAIN_MENU_IMAGE)
                    await channel.send(embed=embed, view=VerifyStartView())

        if not firebase_verification_loop.is_running(): firebase_verification_loop.start()
        if not monitor_chsp.is_running(): monitor_chsp.start()
        if not check_deadlines_loop.is_running(): check_deadlines_loop.start()
        if not check_temp_roles_loop.is_running(): check_temp_roles_loop.start()

bot = MyBot()

# =====================================================================
# АВТО-ВЫДАЧА РОЛИ "НЕЗАРЕГИСТРИРОВАН"
# =====================================================================
@bot.event
async def on_member_join(member):
    if member.guild.id == MAIN_GUILD_ID:
        role = member.guild.get_role(UNREGISTERED_ROLE_ID)
        if role:
            try: await member.add_roles(role)
            except: pass

# =====================================================================
# ПРОВЕРКА ПРАВ
# =====================================================================
def is_creator():
    async def predicate(interaction: discord.Interaction):
        return interaction.user.id == CREATOR_ID
    return app_commands.check(predicate)

def is_ochs_staff():
    async def predicate(interaction: discord.Interaction):
        if interaction.user.id == CREATOR_ID: return True
        return any(role.id in [OCHS_ROLE_1, OCHS_ROLE_2] for role in interaction.user.roles)
    return app_commands.check(predicate)

@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.CheckFailure):
        await interaction.response.send_message(embed=discord.Embed(description="## ❌ У вас нет прав.", color=discord.Color(16711680)), ephemeral=True)

# =====================================================================
# ФУНКЦИИ ДЛЯ РОБЛОКСА И НИКОВ
# =====================================================================
def format_main_nick(member: discord.Member, roblox_username: str) -> str:
    ds_display = member.global_name or member.name
    new_nick = f"{ds_display} (@{roblox_username})"
    if len(new_nick) > 32:
        new_nick = f"@{roblox_username}"
    if len(new_nick) > 32:
        new_nick = new_nick[:32]
    return new_nick

async def get_roblox_username(roblox_id):
    url = f"https://users.roblox.com/v1/users/{roblox_id}"
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers, timeout=5) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data.get("name")
    except: pass
    return None

async def get_all_group_members(group_id):
    members = set()
    cursor = ""
    headers = {"User-Agent": "Mozilla/5.0"}
    
    async with aiohttp.ClientSession() as session:
        while True:
            url = f"https://groups.roblox.com/v1/groups/{group_id}/users?limit=100&sortOrder=Asc"
            if cursor: url += f"&cursor={cursor}"
            
            try:
                async with session.get(url, headers=headers, timeout=10) as resp:
                    if resp.status == 403: return None
                    if resp.status == 429:
                        await asyncio.sleep(5)
                        continue
                    if resp.status != 200: return None
                    
                    data = await resp.json()
                    for user in data.get("data", []):
                        members.add(int(user["user"]["userId"]))
                    
                    cursor = data.get("nextPageCursor")
                    if not cursor: break
                    await asyncio.sleep(0.4)
            except Exception as e:
                print(f"[!] Ошибка парсинга группы {group_id}: {e}")
                return None
    return members

async def get_user_roblox_groups(roblox_id):
    url = f"https://groups.roblox.com/v1/users/{roblox_id}/groups/roles"
    headers = {"User-Agent": "Mozilla/5.0"}
    for attempt in range(3):
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers=headers, timeout=10) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        return [int(group["group"]["id"]) for group in data.get("data", [])]
                    elif resp.status == 429:
                        await asyncio.sleep(5)
                        continue
                    else:
                        return None
        except Exception:
            await asyncio.sleep(2)
    return None

async def get_group_info(group_id):
    url = f"https://groups.roblox.com/v1/groups/{group_id}"
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers, timeout=10) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data.get("name", "Неизвестная группа")
    except: pass
    return "Неизвестная группа"

def extract_group_id(link: str):
    link = link.strip()
    if link.isdigit(): return int(link)
    match = re.search(r'(?:groups|communities)/(\d+)', link)
    if match: return int(match.group(1))
    return None

# =====================================================================
# СПИСОК ПОДОЗРЕВАЕМЫХ (КАНАЛ / ФОРУМ В КАП) — БЕЗ ДУБЛЕЙ
# =====================================================================
async def find_existing_suspect_thread(channel, discord_id: int):
    id_str = str(discord_id)
    threads_to_check = []
    if hasattr(channel, "threads"):
        threads_to_check.extend(channel.threads)
    if hasattr(channel, "archived_threads"):
        try:
            async for t in channel.archived_threads(limit=50):
                threads_to_check.append(t)
        except Exception:
            pass

    for t in threads_to_check:
        if id_str in t.name:
            return t.id
        try:
            starter = t.starter_message or await t.fetch_message(t.id)
            if starter and starter.embeds:
                desc = starter.embeds[0].description or ""
                if id_str in desc:
                    return t.id
        except Exception:
            pass
    return None

async def add_suspect_entry(user: discord.abc.User, roblox_id: int, group_id: int, reason: str, deadline_ts: float = None, moderator_mention: str = "Система"):
    existing_target_id = db.get_suspect_msg_id(user.id)
    if existing_target_id:
        return True, "Уже в базе подозреваемых"

    channel = bot.get_channel(SUSPECTS_CHANNEL_ID)
    if not channel:
        try:
            channel = await bot.fetch_channel(SUSPECTS_CHANNEL_ID)
        except Exception as e:
            print(f"[!] Не удалось найти канал подозреваемых {SUSPECTS_CHANNEL_ID}: {e}")
            return False, f"Канал `{SUSPECTS_CHANNEL_ID}` не найден (`{e}`)"

    is_forum = isinstance(channel, discord.ForumChannel) or hasattr(channel, "create_thread")

    if is_forum:
        found_thread_id = await find_existing_suspect_thread(channel, user.id)
        if found_thread_id:
            db.add_suspect(user.id, found_thread_id, reason, moderator_mention)
            return True, "Ветка уже существует (синхронизировано с БД)"
    else:
        try:
            async for m in channel.history(limit=50):
                if m.author == bot.user and m.embeds:
                    desc = m.embeds[0].description or ""
                    if str(user.id) in desc:
                        db.add_suspect(user.id, m.id, reason, moderator_mention)
                        return True, "Сообщение уже существует (синхронизировано с БД)"
        except Exception:
            pass

    r_nick = await get_roblox_username(roblox_id) if roblox_id else None
    r_str = f"`{r_nick}` (ID: `{roblox_id}`)" if r_nick else (f"ID: `{roblox_id}`" if roblox_id else "`Не привязан`")
    dl_str = f"\n**Дедлайн на выход:** <t:{int(deadline_ts)}:F> (<t:{int(deadline_ts)}:R>)" if deadline_ts else ""

    embed = discord.Embed(
        title="🕵️ Подозреваемый",
        description=f"**Игрок:** {user.mention} (`{user.name}` | `{user.id}`)\n"
                    f"**Roblox:** {r_str}\n"
                    f"**Причина:** {reason}{dl_str}",
        color=discord.Color.orange(),
        timestamp=datetime.datetime.now()
    )
    try:
        if is_forum:
            created = await channel.create_thread(name=f"Подозреваемый | {user.name} ({user.id})", embed=embed)
            thread_obj = created.thread if hasattr(created, "thread") else created
            db.add_suspect(user.id, thread_obj.id, reason, moderator_mention)
            return True, "Создана ветка в форуме"
        else:
            msg = await channel.send(embed=embed)
            db.add_suspect(user.id, msg.id, reason, moderator_mention)
            return True, "Опубликован"
    except Exception as e:
        print(f"[!] Ошибка отправки в канал подозреваемых: {e}")
        return False, f"Ошибка отправки в канал: `{e}`"

async def remove_suspect_entry(discord_id: int):
    channel = bot.get_channel(SUSPECTS_CHANNEL_ID)
    if not channel:
        try:
            channel = await bot.fetch_channel(SUSPECTS_CHANNEL_ID)
        except:
            channel = None
    is_forum = channel and (isinstance(channel, discord.ForumChannel) or hasattr(channel, "create_thread"))
    target_id = db.get_suspect_msg_id(discord_id)
    if target_id and channel:
        try:
            if is_forum:
                thread = channel.get_thread(target_id) if hasattr(channel, "get_thread") else None
                if not thread:
                    thread = await bot.fetch_channel(target_id)
                if thread:
                    await thread.delete()
            else:
                msg = await channel.fetch_message(target_id)
                await msg.delete()
        except:
            pass
    if is_forum and channel:
        try:
            id_str = str(discord_id)
            for t in list(getattr(channel, "threads", [])):
                if id_str in t.name:
                    await t.delete()
        except:
            pass
    db.remove_suspect(discord_id)

# =====================================================================
# ВЕРИФИКАЦИЯ
# =====================================================================
async def push_code_to_firebase(code, discord_id):
    url = f"{FIREBASE_URL}/codes/{code}.json"
    data = {"discord_id": discord_id, "status": "pending"}
    try:
        async with aiohttp.ClientSession() as session:
            await session.put(url, json=data)
    except Exception as e: print(f"[!] Firebase Error: {e}")

async def check_firebase_codes():
    url = f"{FIREBASE_URL}/codes.json"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as resp:
                data = await resp.json()
                if data:
                    for code, info in data.items():
                        if info.get("status") == "activated":
                            discord_id = info.get("discord_id")
                            roblox_id = info.get("roblox_id")
                            avatar_url = info.get("avatar_url", "")
                            
                            existing_ds = db.get_discord_by_roblox(roblox_id)
                            if existing_ds and existing_ds != discord_id:
                                guild = bot.get_guild(MAIN_GUILD_ID)
                                member = guild.get_member(discord_id) if guild else None
                                if member:
                                    try:
                                        await member.send("❌ **Ошибка верификации!** Этот аккаунт Roblox уже привязан к другому пользователю Discord.")
                                    except: pass
                                await session.delete(f"{FIREBASE_URL}/codes/{code}.json")
                                continue

                            db.link_user(discord_id, roblox_id)
                            roblox_username = await get_roblox_username(roblox_id)
                            
                            guild = bot.get_guild(MAIN_GUILD_ID)
                            member = guild.get_member(discord_id) if guild else None
                            if member:
                                role_verify = guild.get_role(VERIFY_ROLE_ID)
                                role_unreg = guild.get_role(UNREGISTERED_ROLE_ID)
                                if role_verify: await member.add_roles(role_verify)
                                if role_unreg and role_unreg in member.roles: await member.remove_roles(role_unreg)
                                
                                try:
                                    if roblox_username:
                                        new_nick = format_main_nick(member, roblox_username)
                                        await member.edit(nick=new_nick)
                                except: pass

                                try:
                                    embed = discord.Embed(
                                        title="✅ Успешная верификация!",
                                        description="Ваш аккаунт Discord успешно привязан к Roblox.\n"
                                                    "Теперь вам доступны все серверы проекта ССРП.\n\n"
                                                    "**Если это не ваш аккаунт**, немедленно напишите в техническую поддержку проекта.\n\n"
                                                    "*Приятной игры на проекте!*",
                                        color=discord.Color.green()
                                    )
                                    embed.add_field(name="Ваш Discord", value=member.mention, inline=True)
                                    embed.add_field(name="Ваш Roblox", value=f"[Профиль](https://www.roblox.com/users/{roblox_id}/profile)\nID: `{roblox_id}`", inline=True)
                                    if avatar_url: embed.set_thumbnail(url=avatar_url)
                                    await member.send(embed=embed)
                                except: pass

                            await session.delete(f"{FIREBASE_URL}/codes/{code}.json")
    except Exception: pass

@tasks.loop(seconds=10)
async def firebase_verification_loop(): await check_firebase_codes()

# =====================================================================
# КОМАНДЫ
# =====================================================================

# --- ПОВТОРНАЯ РАССЫЛКА УВЕДОМЛЕНИЙ ЧСП И СИНХРОНИЗАЦИЯ КАНАЛА ПОДОЗРЕВАЕМЫХ ---
@bot.tree.command(name="сбросить_оповещения_чсп", description="[АДМИН] Переотправить уведомления в ЛС и синхронизировать форум подозреваемых")
@is_creator()
async def reset_chsp_alerts(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    
    pending_list = db.get_all_pending()
    if not pending_list:
        return await interaction.followup.send("📭 Очередь нарушителей (`chsp_pending`) пуста. Запусти `/перепроверить_всех_игроков`.", ephemeral=True)

    main_guild = bot.get_guild(MAIN_GUILD_ID)
    kap_guild = bot.get_guild(KAP_GUILD_ID)
    
    report_lines = []
    for d_id, r_id, g_id, dl, n12, n1 in pending_list:
        g_info = db.get_chsp_group_by_id(g_id)
        group_name = g_info[0] if g_info else f"Группа {g_id}"
        group_link = g_info[1] if g_info else f"https://www.roblox.com/groups/{g_id}"
        
        member = (main_guild.get_member(d_id) if main_guild else None) or (kap_guild.get_member(d_id) if kap_guild else None)
        user_obj = member
        if not user_obj:
            try:
                user_obj = await bot.fetch_user(d_id)
            except:
                user_obj = None
        
        if not user_obj:
            report_lines.append(f"• `{d_id}`: пользователь не найден в Discord")
            continue

        ch_ok, ch_status = await add_suspect_entry(user_obj, r_id, g_id, f"Состоит в группе ЧСП: **{group_name}**", dl)
        
        try:
            view = CheckGroupView(int(g_id))
            dm_text = f"# ⚠️ ВНИМАНИЕ!\nВы в проекте **{group_name}**.\n**У вас есть время на выход до:**\n⏰ <t:{int(dl)}:F> (<t:{int(dl)}:R>)\n\n🔹 [Выйти]({group_link})"
            await user_obj.send(embed=discord.Embed(description=dm_text, color=discord.Color.orange()), view=view)
            dm_status = "✅ ЛС отправлено"
        except discord.Forbidden:
            dm_status = "❌ ЛС закрыты"
        except Exception as e:
            dm_status = f"❌ Ошибка ЛС ({e})"

        report_lines.append(f"• {user_obj.mention} (`{d_id}`): {dm_status} | Форум: {ch_status}")
        await asyncio.sleep(0.5)

    await interaction.followup.send("**Результат повторной рассылки:**\n" + "\n".join(report_lines), ephemeral=True)

# --- ТЕСТ-ДИАГНОСТИКА БАЗЫ ДАННЫХ (ЛИЧНО СОЗДАТЕЛЮ) ---
@bot.tree.command(name="тест_база", description="[АДМИН] Вывести списки ЧСП групп, подозреваемых и ОЧС лично в ЛС")
@is_creator()
async def test_db_dump(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    
    try:
        conn = sqlite3.connect(db.DB_NAME)
        c = conn.cursor()
        
        c.execute("SELECT group_id, group_name, reason, moderator, date FROM chsp_groups")
        chsp_rows = c.fetchall()
        
        c.execute("SELECT * FROM suspects")
        suspects_rows = c.fetchall()
        
        c.execute("SELECT discord_id, roblox_id, group_id, deadline FROM chsp_pending")
        pending_rows = c.fetchall()
        
        c.execute("SELECT discord_id, discord_name, roblox_nick, reason, moderator, date FROM bans ORDER BY id DESC")
        bans_rows = c.fetchall()
        
        conn.close()
    except Exception as e:
        return await interaction.followup.send(f"❌ Ошибка чтения БД: `{e}`", ephemeral=True)

    if chsp_rows:
        chsp_lines = [f"• **{g_name}** (`{g_id}`) — {reason} | Мод: {mod} ({date})" for g_id, g_name, reason, mod, date in chsp_rows]
        chsp_text = "\n".join(chsp_lines)
    else:
        chsp_text = "📭 Пусто"

    susp_lines = []
    seen_ids = set()
    for d_id, r_id, g_id, dl in pending_rows:
        seen_ids.add(d_id)
        susp_lines.append(f"• <@{d_id}> (`{d_id}`) | Roblox ID: `{r_id}` | Группа ID: `{g_id}` | Дедлайн: <t:{int(dl)}:R>")
    for row in suspects_rows:
        d_id = row[0]
        if d_id not in seen_ids:
            reason_val = row[2] if len(row) > 2 else "Не указана"
            susp_lines.append(f"• <@{d_id}> (`{d_id}`) | Причина: {reason_val}")
    susp_text = "\n".join(susp_lines) if susp_lines else "📭 Пусто"

    if bans_rows:
        bans_lines = [f"• **{d_name}** (`{d_id}`) | R: `{r_nick}` — {reason} ({date})" for d_id, d_name, r_nick, reason, mod, date in bans_rows]
        bans_text = "\n".join(bans_lines)
    else:
        bans_text = "📭 Пусто"

    sections = [
        ("🚫 ГРУППЫ В ЧСП", chsp_text, discord.Color.dark_red()),
        ("🕵️ СПИСОК ПОДОЗРЕВАЕМЫХ И ПРЕДУПРЕЖДЕНИЙ", susp_text, discord.Color.orange()),
        ("⛔ СПИСОК ОЧС", bans_text, discord.Color.red())
    ]

    try:
        for title, content, color in sections:
            if len(content) <= 3800:
                await interaction.user.send(embed=discord.Embed(title=title, description=content, color=color))
            else:
                lines = content.split("\n")
                chunk = ""
                part = 1
                for line in lines:
                    if len(chunk) + len(line) + 2 > 3800:
                        await interaction.user.send(embed=discord.Embed(title=f"{title} (ч. {part})", description=chunk, color=color))
                        chunk = line + "\n"
                        part += 1
                    else:
                        chunk += line + "\n"
                if chunk:
                    await interaction.user.send(embed=discord.Embed(title=f"{title} (ч. {part})", description=chunk, color=color))
        
        await interaction.followup.send(
            f"✅ Сводка отправлена тебе в личные сообщения!\n"
            f"• Групп в ЧСП: **{len(chsp_rows)}**\n"
            f"• Подозреваемых/с предупреждением: **{len(susp_lines)}**\n"
            f"• В ОЧС: **{len(bans_rows)}**",
            ephemeral=True
        )
    except discord.Forbidden:
        await interaction.followup.send("❌ Не удалось отправить сообщение в ЛС (у тебя закрыты личные сообщения от бота).", ephemeral=True)
    except Exception as e:
        await interaction.followup.send(f"❌ Ошибка при отправке: `{e}`", ephemeral=True)

# --- ПОДОЗРЕВАЕМЫЙ ---
@bot.tree.command(name="подозреваемый", description="[КАП/ОЧС] Внести или вынести игрока из списка подозреваемых")
@app_commands.describe(action="Выберите действие", user="Пользователь Discord", reason="Причина (обязательно при внесении)")
@app_commands.choices(action=[
    app_commands.Choice(name="Внести в список", value="add"),
    app_commands.Choice(name="Вынести из списка", value="remove")
])
@is_ochs_staff()
async def suspect_cmd(interaction: discord.Interaction, action: app_commands.Choice[str], user: discord.User, reason: str = None):
    await interaction.response.defer(ephemeral=True)
    if action.value == "add":
        if not reason:
            return await interaction.followup.send("❌ Укажите причину при внесении в список подозреваемых.", ephemeral=True)
        roblox_id = db.check_link(user.id)
        ok, status = await add_suspect_entry(user, roblox_id, 0, f"{reason} (Внёс: {interaction.user.mention})", moderator_mention=interaction.user.mention)
        if ok:
            await interaction.followup.send(f"✅ Пользователь {user.mention} внесён в список подозреваемых ({status}).", ephemeral=True)
        else:
            await interaction.followup.send(f"❌ Не удалось опубликовать: {status}", ephemeral=True)
    else:
        await remove_suspect_entry(user.id)
        await interaction.followup.send(f"✅ Пользователь {user.mention} вынесен из списка подозреваемых.", ephemeral=True)

# --- РУЧНОЕ УПРАВЛЕНИЕ СВЯЗКАМИ ---
@bot.tree.command(name="привязать", description="[АДМИН] Вручную привязать Discord к Roblox ID")
@app_commands.describe(user="Пользователь Discord", roblox_id="Числовой ID аккаунта Roblox")
@is_creator()
async def manual_link(interaction: discord.Interaction, user: discord.User, roblox_id: str):
    if not roblox_id.isdigit():
        return await interaction.response.send_message("❌ Roblox ID должен состоять только из цифр.", ephemeral=True)
    
    r_id = int(roblox_id)
    existing_ds = db.get_discord_by_roblox(r_id)
    if existing_ds and existing_ds != user.id:
        return await interaction.response.send_message(f"❌ Этот Roblox ID уже привязан к пользователю <@{existing_ds}> (`{existing_ds}`). Сначала отвяжите его.", ephemeral=True)

    db.link_user(user.id, r_id)
    roblox_username = await get_roblox_username(r_id)
    
    guild = bot.get_guild(MAIN_GUILD_ID)
    member = guild.get_member(user.id) if guild else None
    if member:
        role_verify = guild.get_role(VERIFY_ROLE_ID)
        role_unreg = guild.get_role(UNREGISTERED_ROLE_ID)
        try:
            if role_verify and role_verify not in member.roles: await member.add_roles(role_verify)
            if role_unreg and role_unreg in member.roles: await member.remove_roles(role_unreg)
            if roblox_username:
                await member.edit(nick=format_main_nick(member, roblox_username))
        except: pass

    await interaction.response.send_message(f"✅ Пользователь {user.mention} успешно привязан к Roblox ID `{r_id}`.", ephemeral=True)

@bot.tree.command(name="отвязать", description="[АДМИН] Удалить связку игрока с Roblox")
@app_commands.describe(user="Пользователь Discord")
@is_creator()
async def manual_unlink(interaction: discord.Interaction, user: discord.User):
    if db.unlink_user(user.id):
        guild = bot.get_guild(MAIN_GUILD_ID)
        member = guild.get_member(user.id) if guild else None
        if member:
            role_verify = guild.get_role(VERIFY_ROLE_ID)
            role_unreg = guild.get_role(UNREGISTERED_ROLE_ID)
            try:
                if role_verify and role_verify in member.roles: await member.remove_roles(role_verify)
                if role_unreg and role_unreg not in member.roles: await member.add_roles(role_unreg)
            except: pass
        await interaction.response.send_message(f"✅ Связка для {user.mention} удалена из базы данных.", ephemeral=True)
    else:
        await interaction.response.send_message(f"❌ У пользователя {user.mention} нет привязанного аккаунта.", ephemeral=True)

# --- АДМИНСКИЕ КОМАНДЫ ---
@bot.tree.command(name="обновитьник", description="[АДМИН] Принудительно обновить ники всем верифицированным на основном сервере")
@is_creator()
async def update_all_nicks(interaction: discord.Interaction):
    await interaction.response.send_message("⏳ Начинаю обновление ников на основном сервере...")
    
    try:
        conn = sqlite3.connect(db.DB_NAME)
        c = conn.cursor()
        c.execute("SELECT discord_id, roblox_id FROM links")
        linked_users = c.fetchall()
        conn.close()
    except Exception as e:
        return await interaction.followup.send(f"❌ Ошибка БД: {e}")

    guild = bot.get_guild(MAIN_GUILD_ID)
    if not guild:
        return await interaction.followup.send("❌ Бот не видит Основной сервер.")

    updated_count = 0
    error_count = 0
    no_rights = 0

    for discord_id, roblox_id in linked_users:
        member = guild.get_member(discord_id)
        if not member: continue

        roblox_username = await get_roblox_username(roblox_id)
        await asyncio.sleep(1.2) 
        
        if not roblox_username:
            error_count += 1
            continue

        try:
            new_nick = format_main_nick(member, roblox_username)
            await member.edit(nick=new_nick)
            updated_count += 1
        except discord.Forbidden:
            no_rights += 1
        except:
            error_count += 1

    await interaction.followup.send(f"✅ Готово!\nОбновлено: **{updated_count}**\nОшибка API: **{error_count}**\nНет прав: **{no_rights}**")

@bot.tree.command(name="список_зареганных", description="[АДМИН] Показать всех верифицированных игроков")
@is_creator()
async def list_registered(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    
    try:
        conn = sqlite3.connect(db.DB_NAME)
        c = conn.cursor()
        c.execute("SELECT discord_id, roblox_id FROM links")
        linked_users = c.fetchall()
        conn.close()
    except Exception as e:
        return await interaction.followup.send(f"❌ Ошибка БД: {e}")

    if not linked_users:
        return await interaction.followup.send("📭 В базе пока нет ни одного верифицированного игрока (список пуст).")

    guild = bot.get_guild(MAIN_GUILD_ID)
    if not guild:
        return await interaction.followup.send("❌ Бот не видит Основной сервер (проверьте ID).")
    
    chunks = [linked_users[i:i + 15] for i in range(0, len(linked_users), 15)]
    
    for idx, chunk in enumerate(chunks):
        embed = discord.Embed(
            title=f"📋 Список зарегистрированных (Стр. {idx + 1} из {len(chunks)})",
            color=discord.Color.blue()
        )
        
        text = ""
        for discord_id, roblox_id in chunk:
            member = guild.get_member(discord_id) if guild else None
            name = member.mention if member else f"`{discord_id}`"
            text += f"{name} | Roblox ID: `{roblox_id}`\n"
            
        embed.description = text
        embed.set_footer(text=f"Всего в базе: {len(linked_users)}")
        await interaction.followup.send(embed=embed, ephemeral=True)

@bot.tree.command(name="debug_chsp", description="[АДМИН] Показать, кто из верифицированных состоит в группе")
@app_commands.describe(link="Ссылка на группу Roblox или её ID")
@is_creator()
async def debug_chsp(interaction: discord.Interaction, link: str):
    await interaction.response.defer(ephemeral=True)
    
    group_id = extract_group_id(link)
    if not group_id:
        return await interaction.followup.send("❌ Неверный формат ссылки или ID.", ephemeral=True)
        
    group_name = await get_group_info(group_id)
    group_members = await get_all_group_members(group_id)
    
    try:
        conn = sqlite3.connect(db.DB_NAME)
        c = conn.cursor()
        c.execute("SELECT discord_id, roblox_id FROM links")
        linked_users = c.fetchall()
        conn.close()
    except Exception as e:
        return await interaction.followup.send(f"❌ Ошибка БД: {e}")

    matches = []
    if group_members is not None:
        for discord_id, roblox_id in linked_users:
            if int(roblox_id) in group_members:
                member = bot.get_guild(MAIN_GUILD_ID).get_member(discord_id)
                if member:
                    matches.append(f"👤 **{member.name}** (`{discord_id}`) | Роблокс ID: `{roblox_id}`")
                else:
                    matches.append(f"👤 Discord ID: `{discord_id}` | Роблокс ID: `{roblox_id}`")
    else:
        for discord_id, roblox_id in linked_users:
            u_groups = await get_user_roblox_groups(roblox_id)
            await asyncio.sleep(0.3)
            if u_groups and group_id in u_groups:
                member = bot.get_guild(MAIN_GUILD_ID).get_member(discord_id)
                if member:
                    matches.append(f"👤 **{member.name}** (`{discord_id}`) | Роблокс ID: `{roblox_id}`")
                else:
                    matches.append(f"👤 Discord ID: `{discord_id}` | Роблокс ID: `{roblox_id}`")

    embed = discord.Embed(title=f"🛠 Отладка группы: {group_name}", color=discord.Color.blue())
    
    if matches:
        chunks = [matches[i:i + 15] for i in range(0, len(matches), 15)]
        for idx, chunk in enumerate(chunks):
            embed.add_field(name=f"Совпадения (часть {idx+1})", value="\n".join(chunk), inline=False)
    else:
        embed.description = "❌ В этой группе нет никого из верифицированных пользователей."
        
    total_grp = len(group_members) if group_members is not None else "Закрыта (проверено по профилям)"
    embed.set_footer(text=f"Всего в базе: {len(linked_users)} | В группе: {total_grp}")
    await interaction.followup.send(embed=embed, ephemeral=True)

# --- ЧСП ---
@bot.tree.command(name="чсп", description="Добавить группу в ЧСП")
@app_commands.describe(link="Ссылка", reason="Причина")
@is_creator()
async def add_chsp(interaction: discord.Interaction, link: str, reason: str):
    group_id = extract_group_id(link)
    if not group_id: return await interaction.response.send_message("❌ Неверный формат.", ephemeral=True)
    group_name = await get_group_info(group_id)
    if group_name == "Неизвестная группа": return await interaction.response.send_message("❌ Группа не найдена.", ephemeral=True)
    await interaction.response.send_message(f"⏳ **Принято.** Запускаю проверку.")
    db.add_chsp_group(group_id, group_name, link, reason, interaction.user.name)
    forum_channel = bot.get_channel(CHSP_FORUM_ID)
    if isinstance(forum_channel, discord.ForumChannel):
        try: await forum_channel.create_thread(name=f"ЧСП | {group_name}", embed=discord.Embed(description=f"# 🚫 ЧСП | {group_name}\n**Ссылка:** [Перейти]({link})\n**Причина:** {reason}\n**Модератор:** {interaction.user.mention}", color=discord.Color(16711680)))
        except: pass
    asyncio.create_task(perform_global_chsp_check())

@bot.tree.command(name="вынести-из-чсп", description="Удалить группу из ЧСП")
@app_commands.describe(link="Ссылка")
@is_creator()
async def remove_chsp(interaction: discord.Interaction, link: str):
    await interaction.response.send_message("⏳ Удаляю...")
    group_id = extract_group_id(link)
    if not group_id: return await interaction.followup.send("❌ Неверный формат.")
    group_info = db.get_chsp_group_by_id(group_id)
    if not group_info: return await interaction.followup.send("❌ Этой группы нет в ЧСП.")
    group_name = group_info[0]
    db.remove_chsp_group(group_id)
    await interaction.followup.send(f"✅ Группа **{group_name}** удалена.")

@bot.tree.command(name="перепроверить_всех_игроков", description="[АДМИН] Проверить всех")
@is_creator()
async def force_check(interaction: discord.Interaction):
    await interaction.response.send_message("⏳ Проверяю...")
    result = await perform_global_chsp_check()
    await interaction.followup.send(embed=discord.Embed(description=result, color=discord.Color.blue()))

# --- ОЧС ---
@bot.tree.command(name="очс", description="Забанить везде")
@app_commands.describe(user="Пользователь", reason="Причина", roblox_nick="Ник в РБ", proof="Док-во")
@is_ochs_staff()
async def ochs(interaction: discord.Interaction, user: discord.User, reason: str, roblox_nick: str = None, proof: str = None):
    if user.id == interaction.user.id: return await interaction.response.send_message("❌ Нельзя себя!", ephemeral=True)
    await interaction.response.send_message(f"⏳ Обрабатываю...")
    
    if not roblox_nick:
        linked_r_id = db.check_link(user.id)
        if linked_r_id:
            r_name = await get_roblox_username(linked_r_id)
            roblox_nick = f"{r_name} (ID: {linked_r_id})" if r_name else f"ID: {linked_r_id}"
        else:
            roblox_nick = "Роблокс не привязан"

    await perform_ochs(user, reason, roblox_nick, proof, interaction.user.mention)
    await interaction.followup.send(embed=discord.Embed(description=f"# ✅ {user.mention} забанен.", color=discord.Color(16711680)))

@bot.tree.command(name="вынести-из-очс", description="Разбанить")
@is_ochs_staff()
async def unban(interaction: discord.Interaction, user: discord.User): await handle_unban(interaction, user)

@bot.tree.command(name="очс-список", description="Показать ЧС")
@is_ochs_staff()
async def list_bans(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=False)
    bans = db.get_all_bans()
    if not bans: return await interaction.followup.send("📭 Пусто.")
    for i in range(0, len(bans), 5):
        desc = "# 📋 ОЧС\n\n"
        for d_id, d_name, r_nick, reason, mod, date, proof in bans[i:i+5]:
            desc += f"**👤 {d_name}** (`{d_id}`)\n**R:** {r_nick}\n**Причина:** {reason}\n**Мод:** {mod}\n**Дата:** {date}\n\n"
        await interaction.followup.send(embed=discord.Embed(description=desc, color=discord.Color(16711680)))

# --- РОЛИ ---
@bot.tree.command(name="времроль", description="Выдать роль")
@app_commands.describe(user="Кому", role="Какую", hours="Часов")
@is_ochs_staff()
async def temp_role(interaction: discord.Interaction, user: discord.Member, role: discord.Role, hours: float = 1.0):
    expire = datetime.datetime.now().timestamp() + (hours * 3600)
    try: await user.add_roles(role)
    except Exception as e: return await interaction.response.send_message(f"❌ Ошибка: {e}", ephemeral=True)
    db.add_temp_role(user.id, role.id, expire)
    await interaction.response.send_message(embed=discord.Embed(description=f"## ✅ Роль выдана на {hours} ч.", color=discord.Color(16711680)), ephemeral=True)

@bot.tree.command(name="снятьроль", description="Снять роль")
@app_commands.describe(user="У кого", role="Какую")
@is_ochs_staff()
async def remove_role(interaction: discord.Interaction, user: discord.Member, role: discord.Role):
    try:
        await user.remove_roles(role)
        await interaction.response.send_message(embed=discord.Embed(description="## ✅ Роль снята.", color=discord.Color(16711680)), ephemeral=True)
    except Exception as e: await interaction.response.send_message(f"❌ Ошибка: {e}", ephemeral=True)

# --- ПРОФИЛЬ ---
@bot.tree.command(name="профиль", description="Ваш профиль")
async def profile(interaction: discord.Interaction, user: discord.User = None):
    await interaction.response.defer(ephemeral=True)
    target = user or interaction.user
    roblox_id = db.check_link(target.id)
    if not roblox_id: return await interaction.followup.send(f"❌ {target.mention} не верифицирован. Нажмите кнопку в канале верификации.", ephemeral=True)
    embed = discord.Embed(description=f"## 👤 {target.mention}\n**Roblox ID:** `{roblox_id}`\n[Профиль](https://www.roblox.com/users/{roblox_id}/profile)", color=discord.Color(16711680))
    await interaction.followup.send(embed=embed, ephemeral=True)

# =====================================================================
# ЛОГИКА ЧСП, ОЧС И ВРЕМЕННЫХ РОЛЕЙ
# =====================================================================
@tasks.loop(minutes=1)
async def check_temp_roles_loop():
    expired_roles = db.get_expired_temp_roles()
    if not expired_roles:
        return
    guild = bot.get_guild(MAIN_GUILD_ID)
    for rec_id, discord_id, role_id in expired_roles:
        if guild:
            member = guild.get_member(discord_id)
            role = guild.get_role(role_id)
            if member and role and role in member.roles:
                try:
                    await member.remove_roles(role, reason="Истек срок временной роли")
                except:
                    pass
        db.remove_temp_role_record(rec_id)

async def perform_global_chsp_check():
    chsp_groups = db.get_all_chsp_groups()
    if not chsp_groups: return "Групп в ЧСП нет."
    
    conn = sqlite3.connect(db.DB_NAME)
    c = conn.cursor()
    c.execute("SELECT discord_id, roblox_id FROM links")
    linked_users = c.fetchall()
    conn.close()

    warned_count, checked_users = 0, 0
    main_guild = bot.get_guild(MAIN_GUILD_ID)
    kap_guild = bot.get_guild(KAP_GUILD_ID)
    if not main_guild: return "❌ Бот не на Основном."

    pending_list = db.get_all_pending()
    pending_dict = {}
    for d_id, r_id, g_id, dl, n12, n1 in pending_list:
        if d_id not in pending_dict: pending_dict[d_id] = {}
        pending_dict[d_id][int(g_id)] = True

    chsp_map = {int(g_id): (g_name, g_link) for g_id, g_name, g_link in chsp_groups}

    for discord_id, roblox_id in linked_users:
        if db.is_banned(discord_id): continue
        checked_users += 1
        r_id_int = int(roblox_id)

        user_groups = await get_user_roblox_groups(r_id_int)
        await asyncio.sleep(0.35)

        if user_groups is None:
            continue

        matched_group = None
        for g_id_int, (group_name, group_link) in chsp_map.items():
            if g_id_int in user_groups:
                matched_group = (g_id_int, group_name, group_link)
                break

        if matched_group:
            g_id_int, group_name, group_link = matched_group
            
            member = main_guild.get_member(discord_id) or (kap_guild.get_member(discord_id) if kap_guild else None)
            user_obj = member
            if not user_obj:
                try:
                    user_obj = await bot.fetch_user(discord_id)
                except:
                    user_obj = None

            if discord_id not in pending_dict or g_id_int not in pending_dict[discord_id]:
                strikes = db.get_strikes(discord_id)
                hours = 12 if strikes > 0 else 72
                deadline = datetime.datetime.now().timestamp() + (hours * 3600)

                db.add_pending_chsp(discord_id, r_id_int, g_id_int, deadline)
                if discord_id not in pending_dict: pending_dict[discord_id] = {}
                pending_dict[discord_id][g_id_int] = True
                warned_count += 1

                if user_obj:
                    await add_suspect_entry(user_obj, r_id_int, g_id_int, f"Состоит в группе ЧСП: **{group_name}**", deadline)

                if user_obj:
                    try:
                        view = CheckGroupView(g_id_int)
                        dm_text = f"# ⚠️ ВНИМАНИЕ!\nВы в проекте **{group_name}**.\n**У вас {hours} часов на выход.**\n⏰ <t:{int(deadline)}:F>\n\n🔹 [Выйти]({group_link})"
                        await user_obj.send(embed=discord.Embed(description=dm_text, color=discord.Color.orange()), view=view)
                    except: pass
            else:
                if user_obj and not db.get_suspect_msg_id(discord_id):
                    await add_suspect_entry(user_obj, r_id_int, g_id_int, f"Состоит в группе ЧСП: **{group_name}**")
        else:
            if discord_id in pending_dict:
                for g_id_int in list(pending_dict[discord_id].keys()):
                    db.remove_pending_chsp(discord_id, g_id_int)
                    db.add_strike(discord_id)
                    await remove_suspect_entry(discord_id)
                    try:
                        member = main_guild.get_member(discord_id) or (kap_guild.get_member(discord_id) if kap_guild else None)
                        if member: await member.send(embed=discord.Embed(description=f"✅ **Обвинения сняты**\nВы вышли из плохой группы.", color=discord.Color.green()))
                    except: pass
                    del pending_dict[discord_id][g_id_int]
                    
    return f"✅ Проверено: **{checked_users}**. Новых предупреждений: **{warned_count}**."

@tasks.loop(minutes=10)
async def monitor_chsp(): await perform_global_chsp_check()

@tasks.loop(minutes=1)
async def check_deadlines_loop():
    warnings = db.get_warnings_to_send()
    for d_id, g_id, dl, g_name, g_link in warnings:
        try:
            user = await bot.fetch_user(d_id)
            view = CheckGroupView(g_id)
            await user.send(embed=discord.Embed(description=f"🚨 **ОСТАЛСЯ 1 ЧАС!**\nГруппа **{g_name}**.\n<t:{int(dl)}:R>", color=discord.Color.red()), view=view)
            db.update_reminder_flag(d_id, g_id, "notified_1h")
        except: pass

    expired = db.get_expired_pending()
    for d_id, g_id, r_id in expired:
        try:
            user = await bot.fetch_user(d_id)
            g_info = db.get_chsp_group_by_id(g_id)
            g_name = g_info[0] if g_info else "Неизвестная"
            r_name = await get_roblox_username(r_id)
            r_str = f"{r_name} (ID: {r_id})" if r_name else f"ID: {r_id}"
            await perform_ochs(user, f"Не вышел из ЧСП ({g_name})", r_str, None, "Система")
            db.remove_pending_chsp(d_id, g_id)
            await remove_suspect_entry(d_id)
        except: pass

async def perform_ochs(user: discord.User, reason: str, roblox_nick: str, proof: str, moderator_name: str):
    now = datetime.datetime.now()
    time_str = now.strftime("%d.%m.%Y в %H:%M")
    try: await user.send(embed=discord.Embed(description=f"# 🚫 БЛОКИРОВКА\n**Причина:** {reason}\n**Модератор:** {moderator_name}\n**Дата:** {time_str}\n\n{APPEAL_LINK}", color=discord.Color(16711680)))
    except: pass

    await remove_suspect_entry(user.id)

    forum_channel = bot.get_channel(KAP_FORUM_ID)
    forum_embed = discord.Embed(
        description=f"# ОЧС | {user.name}\n"
                    f"**Discord:** {user.mention} (`{user.name}`)\n"
                    f"**Roblox:** `{roblox_nick}`\n"
                    f"**Причина:** {reason}\n"
                    f"**Модератор:** {moderator_name}\n"
                    f"**Дата:** {time_str}",
        color=discord.Color(16711680)
    )
    if isinstance(forum_channel, discord.ForumChannel):
        try: await forum_channel.create_thread(name=f"ОЧС | {user.name}", embed=forum_embed)
        except: pass

    try: db.add_ban(user.id, user.name, roblox_nick, reason, moderator_name, proof)
    except: pass

    async def ban_guild(g_id):
        guild = bot.get_guild(g_id)
        if not guild: return
        try: await asyncio.wait_for(guild.ban(user, reason=f"ОЧС: {reason}"), timeout=3.0)
        except: pass
    await asyncio.gather(*[ban_guild(g_id) for g_id in GUILDS.keys()])

async def handle_unban(interaction: discord.Interaction, user: discord.User):
    await interaction.response.send_message(f"⏳ Разбаниваю {user.mention}...")
    async def unban_guild(g_id):
        guild = bot.get_guild(g_id)
        if not guild: return
        try:
            await guild.fetch_ban(user)
            await asyncio.wait_for(guild.unban(user, reason="Вынесен из ОЧС"), timeout=3.0)
        except: pass
    await asyncio.gather(*[unban_guild(g_id) for g_id in GUILDS.keys()])
    try:
        db.remove_ban(user.id)
        db.remove_pending_chsp(user.id)
        await remove_suspect_entry(user.id)
        db_status = "✅ Удален"
    except: db_status = "❌ Ошибка"
    await interaction.followup.send(embed=discord.Embed(description=f"# ✅ Вынесен из ОЧС {user.mention}\n{db_status}", color=discord.Color(16711680)))

bot.run(TOKEN)
