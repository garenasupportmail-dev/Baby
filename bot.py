import os
import json
import logging
import threading
import time
import re
from datetime import datetime, time as dtime
from zoneinfo import ZoneInfo
from flask import Flask
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ChatPermissions
from telegram.ext import Application, CommandHandler, ContextTypes, CallbackQueryHandler, MessageHandler, filters
from telegram.constants import ParseMode

# ============ LOGGING ============
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# ============ FLASK ============
flask_app = Flask(__name__)

@flask_app.route('/')
@flask_app.route('/health')
def health():
    return "BOT RUNNING", 200

def run_flask():
    try:
        port = int(os.environ.get('PORT', 5000))
        flask_app.run(host='0.0.0.0', port=port, debug=False, use_reloader=False)
    except Exception as e:
        logger.error(f"Flask error: {e}")

# ============ CONFIG ============
BOT_TOKEN = os.environ.get('BOT_TOKEN')
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN environment variable is not set!")

# Owner ID - Default set to 8471373583, can be overridden by env
OWNER_ID = int(os.environ.get('OWNER_ID', 8471373583))
CHANNEL_INVITE_LINK = os.environ.get('CHANNEL_INVITE_LINK', "https://t.me/+5Z_XCSm-BzE4YTJl")
CHANNEL_DISPLAY_NAME = os.environ.get('CHANNEL_DISPLAY_NAME', "KALYUG ESCROW")

ADMINS_FILE = "admins.json"
GROUPS_FILE = "groups.json"
WARN_FILE = "warns.json"
MAX_ADMINS = 25
IST = ZoneInfo("Asia/Kolkata")

# ============ STYLISH FONTS ============
STYLISH = {
    'A': '𝐀', 'B': '𝐁', 'C': '𝐂', 'D': '𝐃', 'E': '𝐄', 'F': '𝐅',
    'G': '𝐆', 'H': '𝐇', 'I': '𝐈', 'J': '𝐉', 'K': '𝐊', 'L': '𝐋',
    'M': '𝐌', 'N': '𝐍', 'O': '𝐎', 'P': '𝐏', 'Q': '𝐐', 'R': '𝐑',
    'S': '𝐒', 'T': '𝐓', 'U': '𝐔', 'V': '𝐕', 'W': '𝐖', 'X': '𝐗',
    'Y': '𝐘', 'Z': '𝐙',
    'a': '𝐚', 'b': '𝐛', 'c': '𝐜', 'd': '𝐝', 'e': '𝐞', 'f': '𝐟',
    'g': '𝐠', 'h': '𝐡', 'i': '𝐢', 'j': '𝐣', 'k': '𝐤', 'l': '𝐥',
    'm': '𝐦', 'n': '𝐧', 'o': '𝐨', 'p': '𝐩', 'q': '𝐪', 'r': '𝐫',
    's': '𝐬', 't': '𝐭', 'u': '𝐮', 'v': '𝐯', 'w': '𝐰', 'x': '𝐱',
    'y': '𝐲', 'z': '𝐳',
    '0': '𝟎', '1': '𝟏', '2': '𝟐', '3': '𝟑', '4': '𝟒',
    '5': '𝟓', '6': '𝟔', '7': '𝟕', '8': '𝟖', '9': '𝟗'
}

def stylish(text):
    result = ""
    for char in text:
        if char in STYLISH:
            result += STYLISH[char]
        else:
            result += char
    return result

# ============ LOAD/SAVE ============
def load_json(fp, default):
    if os.path.exists(fp):
        try:
            with open(fp, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"Failed to load {fp}: {e}")
    return default

def save_json(fp, data):
    try:
        with open(fp, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception as e:
        logger.warning(f"Failed to save {fp}: {e}")

admins = load_json(ADMINS_FILE, {})
groups = load_json(GROUPS_FILE, {})
warns = load_json(WARN_FILE, {})

# ============ HELPERS ============
def is_owner(uid):
    return uid == OWNER_ID

def is_approved_admin(uid):
    return is_owner(uid) or str(uid) in admins

def is_bot_admin(uid):
    return is_owner(uid) or str(uid) in admins

def group_entry(chat_id):
    cid = str(chat_id)
    if cid not in groups:
        groups[cid] = {"locked": False, "lock_time": None, "unlock_time": None, "speeches": []}
        save_json(GROUPS_FILE, groups)
    return groups[cid]

def is_group_admin(update, context):
    uid = update.effective_user.id
    if is_bot_admin(uid):
        return True
    try:
        member = context.bot.get_chat_member(update.effective_chat.id, uid)
        return member.status in ["administrator", "creator"]
    except Exception:
        return False

# ============ WARN WORDS ============
WARN_WORDS = ['bad', 'shit', 'fuck', 'idiot', 'stupid', 'dumb', 'bastard', 'niga']
BAN_WORDS = ['death', 'kill', 'suicide', 'threat', 'abuse', 'scam', 'fraud']

async def check_words(update, context):
    if not update.message or not update.message.text:
        return
    
    text = update.message.text.lower()
    user_id = update.effective_user.id
    chat_id = update.effective_chat.id
    
    # Check if user is admin or owner
    if is_approved_admin(user_id) or is_group_admin(update, context):
        return
    
    # Check for ban words - instant ban
    for word in BAN_WORDS:
        if word in text:
            try:
                await context.bot.ban_chat_member(chat_id, user_id)
                msg = f"""
{stylish('USER BANNED')}

@{update.effective_user.username or 'User'} {stylish('has been banned for using abusive language')}!
{stylish('Reason')}: {word}
{stylish('Action')}: {stylish('INSTANT BAN')}
"""
                await update.message.reply_text(msg, parse_mode=ParseMode.HTML)
                return
            except Exception as e:
                logger.warning(f"Ban failed: {e}")
            return
    
    # Check for warn words
    for word in WARN_WORDS:
        if word in text:
            uid = str(user_id)
            cid = str(chat_id)
            key = f"{cid}_{uid}"
            
            if key not in warns:
                warns[key] = {"count": 0, "warns": []}
            
            warns[key]["count"] += 1
            warns[key]["warns"].append({"word": word, "time": str(datetime.now())})
            save_json(WARN_FILE, warns)
            
            warn_count = warns[key]["count"]
            
            if warn_count >= 3:
                try:
                    await context.bot.restrict_chat_member(
                        chat_id, 
                        user_id,
                        ChatPermissions(can_send_messages=False)
                    )
                    msg = f"""
{stylish('USER MUTED')}

@{update.effective_user.username or 'User'} {stylish('has been muted for 3 warnings')}!
{stylish('Warning')}: {warn_count}/3
{stylish('Action')}: {stylish('MUTED')}
"""
                    await update.message.reply_text(msg, parse_mode=ParseMode.HTML)
                    warns[key]["count"] = 0
                    save_json(WARN_FILE, warns)
                    return
                except Exception as e:
                    logger.warning(f"Mute failed: {e}")
            else:
                remaining = 3 - warn_count
                msg = f"""
{stylish('WARNING')} {warn_count}/3

@{update.effective_user.username or 'User'} {stylish('please avoid using inappropriate words')}!
{stylish('Word')}: {word}
{stylish('Remaining warnings')}: {remaining}

{stylish('Next violation will result in mute')}!
"""
                await update.message.reply_text(msg, parse_mode=ParseMode.HTML)
                await update.message.delete()
                return

# ============ LOCK / UNLOCK ============
LOCKED_PERMS = ChatPermissions(
    can_send_messages=False, can_send_audios=False, can_send_documents=False,
    can_send_photos=False, can_send_videos=False, can_send_video_notes=False,
    can_send_voice_notes=False, can_send_polls=False, can_send_other_messages=False,
    can_add_web_page_previews=False,
)
UNLOCKED_PERMS = ChatPermissions(
    can_send_messages=True, can_send_audios=True, can_send_documents=True,
    can_send_photos=True, can_send_videos=True, can_send_video_notes=True,
    can_send_voice_notes=True, can_send_polls=True, can_send_other_messages=True,
    can_add_web_page_previews=True,
)

async def lock_cmd(update, context):
    chat = update.effective_chat
    
    if chat.type not in ("group", "supergroup"):
        await update.message.reply_text("This only works in groups!")
        return
    
    if not is_group_admin(update, context):
        await update.message.reply_text("Only admins can use this!")
        return
    
    try:
        await context.bot.set_chat_permissions(chat.id, LOCKED_PERMS)
        group_entry(chat.id)["locked"] = True
        save_json(GROUPS_FILE, groups)
        
        msg = f"""
{stylish('GROUP LOCKED')}

{stylish('KALL SE DEALS SURU KRTE HAI')}

{stylish('THNX FOR SUPPORTING KALYUG ESCROW')}
        """
        await update.message.reply_text(msg, parse_mode=ParseMode.HTML)
    except Exception as e:
        await update.message.reply_text("Failed to lock! Make sure bot is admin with restrict permissions.")

async def unlock_cmd(update, context):
    chat = update.effective_chat
    
    if chat.type not in ("group", "supergroup"):
        await update.message.reply_text("This only works in groups!")
        return
    
    if not is_group_admin(update, context):
        await update.message.reply_text("Only admins can use this!")
        return
    
    try:
        await context.bot.set_chat_permissions(chat.id, UNLOCKED_PERMS)
        group_entry(chat.id)["locked"] = False
        save_json(GROUPS_FILE, groups)
        
        msg = f"""
{stylish('GROUP UNLOCKED')}

{stylish('DEALS FREELY NOW')}

{stylish('IF ANY SUPPORT')}
{stylish('@ERRORLIVE')}
        """
        await update.message.reply_text(msg, parse_mode=ParseMode.HTML)
    except Exception as e:
        await update.message.reply_text("Failed to unlock! Make sure bot is admin with restrict permissions.")

# ============ TIME ============
async def time_cmd(update, context):
    now = datetime.now(IST)
    msg = f"""
{stylish('BOT TIME')}

{stylish('Current Time')}: {now.strftime('%Y-%m-%d %H:%M:%S')}
{stylish('Timezone')}: IST
    """
    await update.message.reply_text(msg, parse_mode=ParseMode.HTML)

# ============ SEND PHOTO ============
async def sendphoto_cmd(update, context):
    user = update.effective_user
    
    if not is_approved_admin(user.id):
        await update.message.reply_text("Only approved admins can use this!")
        return
    
    if not context.args:
        await update.message.reply_text("Usage: /sendphoto <image_link>")
        return
    
    if update.effective_chat.type == "private":
        await update.message.reply_text("Please use this command in the group!")
        return
    
    link = context.args[0]
    try:
        await context.bot.send_photo(update.effective_chat.id, photo=link)
    except Exception as e:
        await update.message.reply_text(f"Failed to send photo: {e}")

# ============ SEND GIF ============
async def sendgif_cmd(update, context):
    user = update.effective_user
    
    if not is_approved_admin(user.id):
        await update.message.reply_text("Only approved admins can use this!")
        return
    
    if not context.args:
        await update.message.reply_text("Usage: /sendgif <gif_link>")
        return
    
    if update.effective_chat.type == "private":
        await update.message.reply_text("Please use this command in the group!")
        return
    
    link = context.args[0]
    try:
        await context.bot.send_animation(update.effective_chat.id, animation=link)
    except Exception as e:
        await update.message.reply_text(f"Failed to send GIF: {e}")

# ============ SEND VOICE ============
async def sendaudio_cmd(update, context):
    user = update.effective_user
    
    if not is_approved_admin(user.id):
        await update.message.reply_text("Only approved admins can use this!")
        return
    
    if update.effective_chat.type == "private":
        await update.message.reply_text("Please use this command in the group!")
        return
    
    if update.message and update.message.voice:
        try:
            await context.bot.send_voice(update.effective_chat.id, update.message.voice.file_id)
            await update.message.reply_text("Voice message sent to group!")
        except Exception as e:
            await update.message.reply_text(f"Failed to send voice: {e}")
    else:
        await update.message.reply_text("Please send a voice message with /sendaudio command!")

# ============ APPROVE ADMIN ============
async def approve_cmd(update, context):
    user = update.effective_user
    
    if not is_owner(user.id):
        await update.message.reply_text("Only owner can approve admins!")
        return
    
    if not context.args:
        await update.message.reply_text("Usage: /approve USER_ID")
        return
    
    try:
        target_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Invalid USER_ID!")
        return
    
    if is_approved_admin(target_id):
        await update.message.reply_text("User is already an admin!")
        return
    
    try:
        chat = await context.bot.get_chat(target_id)
        name = chat.first_name or chat.username or str(target_id)
    except:
        name = str(target_id)
    
    admins[str(target_id)] = name
    save_json(ADMINS_FILE, admins)
    
    await update.message.reply_text(f"Admin added: {name} ({target_id})")
    
    try:
        await context.bot.send_message(
            target_id,
            "You have been approved as an admin!\nUse /help to see all commands."
        )
    except:
        pass

# ============ REMOVE ADMIN ============
async def removeadmin_cmd(update, context):
    user = update.effective_user
    
    if not is_owner(user.id):
        await update.message.reply_text("Only owner can remove admins!")
        return
    
    if not context.args:
        await update.message.reply_text("Usage: /removeadmin USER_ID")
        return
    
    target_id = context.args[0]
    
    if target_id not in admins:
        await update.message.reply_text("User is not an admin!")
        return
    
    removed = admins.pop(target_id)
    save_json(ADMINS_FILE, admins)
    
    await update.message.reply_text(f"Admin removed: {removed} ({target_id})")

# ============ LIST ADMINS ============
async def adminlist_cmd(update, context):
    user = update.effective_user
    
    if not is_approved_admin(user.id):
        await update.message.reply_text("Only admins can use this!")
        return
    
    if not admins:
        await update.message.reply_text("No admins added yet!")
        return
    
    msg = f"{stylish('ADMIN LIST')}\n\n"
    for uid, name in admins.items():
        msg += f"• {name} (`{uid}`)\n"
    
    await update.message.reply_text(msg, parse_mode=ParseMode.HTML)

# ============ BROADCAST ============
async def broadcast_cmd(update, context):
    user = update.effective_user
    
    if not is_approved_admin(user.id):
        await update.message.reply_text("Only admins can use this!")
        return
    
    if not context.args:
        await update.message.reply_text("Usage: /broadcast <message>")
        return
    
    msg = " ".join(context.args)
    sent = 0
    failed = 0
    
    await update.message.reply_text(f"Broadcasting to {len(groups)} groups...")
    
    for chat_id in list(groups.keys()):
        try:
            await context.bot.send_message(
                int(chat_id),
                f"{stylish('ANNOUNCEMENT')}\n\n{msg}",
                parse_mode=ParseMode.HTML
            )
            sent += 1
        except:
            failed += 1
    
    await update.message.reply_text(f"Sent: {sent} | Failed: {failed}")

# ============ SCHEDULED LOCK ============
async def setlock_cmd(update, context):
    if not is_group_admin(update, context):
        await update.message.reply_text("Only admins can use this!")
        return
    
    if not context.args:
        await update.message.reply_text("Usage: /setlock HH:MM (24-hour format)")
        return
    
    try:
        time_str = context.args[0]
        hour, minute = map(int, time_str.split(':'))
        if hour < 0 or hour > 23 or minute < 0 or minute > 59:
            raise ValueError
    except:
        await update.message.reply_text("Invalid time format! Use HH:MM (24-hour)")
        return
    
    entry = group_entry(update.effective_chat.id)
    entry["lock_time"] = time_str
    save_json(GROUPS_FILE, groups)
    
    await update.message.reply_text(f"Auto-lock set to {time_str} IST daily!")

# ============ SCHEDULED UNLOCK ============
async def setunlock_cmd(update, context):
    if not is_group_admin(update, context):
        await update.message.reply_text("Only admins can use this!")
        return
    
    if not context.args:
        await update.message.reply_text("Usage: /setunlock HH:MM (24-hour format)")
        return
    
    try:
        time_str = context.args[0]
        hour, minute = map(int, time_str.split(':'))
        if hour < 0 or hour > 23 or minute < 0 or minute > 59:
            raise ValueError
    except:
        await update.message.reply_text("Invalid time format! Use HH:MM (24-hour)")
        return
    
    entry = group_entry(update.effective_chat.id)
    entry["unlock_time"] = time_str
    save_json(GROUPS_FILE, groups)
    
    await update.message.reply_text(f"Auto-unlock set to {time_str} IST daily!")

# ============ START ============
async def start_cmd(update, context):
    user = update.effective_user
    uid = user.id
    is_admin = is_approved_admin(uid)
    
    if update.effective_chat.type == "private":
        if is_admin:
            msg = f"""
{stylish('WELCOME TO KALYUG ESCROW BOT')}

{stylish('User')}: {user.first_name}
{stylish('ID')}: {uid}
{stylish('Role')}: {stylish('ADMIN')}

{stylish('ADMIN COMMANDS')}:

{stylish('/lock')} - Lock group
{stylish('/unlock')} - Unlock group
{stylish('/time')} - Bot time
{stylish('/sendphoto LINK')} - Send photo
{stylish('/sendgif LINK')} - Send GIF
{stylish('/sendaudio')} - Send voice
{stylish('/adminlist')} - List admins
{stylish('/broadcast MESSAGE')} - Broadcast
{stylish('/setlock HH:MM')} - Auto lock
{stylish('/setunlock HH:MM')} - Auto unlock

{stylish('CHANNEL')}: @KALYUGESCROWSERVICE
"""
        else:
            msg = f"""
{stylish('WELCOME TO KALYUG ESCROW BOT')}

{stylish('User')}: {user.first_name}
{stylish('ID')}: {uid}

{stylish('CHANNEL')}: @KALYUGESCROWSERVICE

{stylish('This bot is for group management and escrow services')}

{stylish('Join the channel for updates')}!
"""
        
        keyboard = [[InlineKeyboardButton("Join Channel", url=CHANNEL_INVITE_LINK)]]
        await update.message.reply_text(
            msg,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode=ParseMode.HTML
        )
    else:
        await update.message.reply_text(
            f"{stylish('KALYUG ESCROW BOT')}\n\nBot is active here!",
            parse_mode=ParseMode.HTML
        )

# ============ HELP ============
async def help_cmd(update, context):
    user = update.effective_user
    uid = user.id
    is_admin = is_approved_admin(uid)
    
    if not is_admin:
        msg = f"""
{stylish('HELP MENU')}

{stylish('This bot is for group management')}

{stylish('Commands are only for approved admins')}

{stylish('Join')}: @KALYUGESCROWSERVICE
{stylish('Support')}: @ERRORLIVE
"""
        await update.message.reply_text(msg, parse_mode=ParseMode.HTML)
        return
    
    msg = f"""
{stylish('HELP MENU')}

{stylish('ADMIN COMMANDS')}:

{stylish('/lock')} - Lock group
{stylish('/unlock')} - Unlock group
{stylish('/time')} - Bot time
{stylish('/sendphoto LINK')} - Send photo
{stylish('/sendgif LINK')} - Send GIF
{stylish('/sendaudio')} - Send voice
{stylish('/adminlist')} - List admins
{stylish('/broadcast MESSAGE')} - Broadcast
{stylish('/setlock HH:MM')} - Auto lock
{stylish('/setunlock HH:MM')} - Auto unlock

{stylish('OWNER COMMANDS')}:
{stylish('/approve USER_ID')} - Approve admin
{stylish('/removeadmin USER_ID')} - Remove admin

{stylish('SUPPORT')}: @ERRORLIVE
"""
    await update.message.reply_text(msg, parse_mode=ParseMode.HTML)

# ============ MESSAGE HANDLER ============
async def handle_message(update, context):
    user = update.effective_user
    
    # Voice message handler
    if update.message and update.message.voice:
        if not is_approved_admin(user.id):
            await update.message.reply_text("Only approved admins can send voice messages!")
            return
        
        if update.effective_chat.type == "private":
            await update.message.reply_text("Please use this command in the group!")
            return
        
        try:
            await context.bot.send_voice(update.effective_chat.id, update.message.voice.file_id)
            await update.message.reply_text("Voice message forwarded!")
        except Exception as e:
            await update.message.reply_text(f"Failed to send voice: {e}")
        return
    
    # Word filter - only in groups
    if update.effective_chat.type in ("group", "supergroup"):
        await check_words(update, context)

# ============ ERROR HANDLER ============
async def error_handler(update, context):
    logger.error(f"Update {update} caused error: {context.error}", exc_info=context.error)

# ============ MAIN ============
def schedule_group_jobs(app, chat_id):
    cid_str = str(chat_id)
    entry = group_entry(chat_id)
    
    if entry.get("lock_time"):
        try:
            t = entry["lock_time"].split(':')
            hour, minute = int(t[0]), int(t[1])
            time_obj = dtime(hour=hour, minute=minute)
            
            async def auto_lock_job(context):
                try:
                    await context.bot.set_chat_permissions(chat_id, LOCKED_PERMS)
                    await context.bot.send_message(chat_id, f"{stylish('GROUP AUTO-LOCKED')}")
                except:
                    pass
            
            app.job_queue.run_daily(auto_lock_job, time=time_obj.replace(tzinfo=IST), name=f"lock_{cid_str}")
        except:
            pass
    
    if entry.get("unlock_time"):
        try:
            t = entry["unlock_time"].split(':')
            hour, minute = int(t[0]), int(t[1])
            time_obj = dtime(hour=hour, minute=minute)
            
            async def auto_unlock_job(context):
                try:
                    await context.bot.set_chat_permissions(chat_id, UNLOCKED_PERMS)
                    await context.bot.send_message(chat_id, f"{stylish('GROUP AUTO-UNLOCKED')}")
                except:
                    pass
            
            app.job_queue.run_daily(auto_unlock_job, time=time_obj.replace(tzinfo=IST), name=f"unlock_{cid_str}")
        except:
            pass

def main():
    if OWNER_ID == 0:
        logger.error("OWNER_ID environment variable is not set!")
        return
    
    logger.info("Starting KALYUG ESCROW BOT...")
    
    # Start Flask
    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()
    logger.info(f"Flask server started on port {os.environ.get('PORT', 5000)}")
    
    # Create application
    app = Application.builder().token(BOT_TOKEN).connect_timeout(60).read_timeout(60).build()
    
    # Add handlers
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("lock", lock_cmd))
    app.add_handler(CommandHandler("unlock", unlock_cmd))
    app.add_handler(CommandHandler("time", time_cmd))
    app.add_handler(CommandHandler("sendphoto", sendphoto_cmd))
    app.add_handler(CommandHandler("sendgif", sendgif_cmd))
    app.add_handler(CommandHandler("sendaudio", sendaudio_cmd))
    app.add_handler(CommandHandler("approve", approve_cmd))
    app.add_handler(CommandHandler("removeadmin", removeadmin_cmd))
    app.add_handler(CommandHandler("adminlist", adminlist_cmd))
    app.add_handler(CommandHandler("broadcast", broadcast_cmd))
    app.add_handler(CommandHandler("setlock", setlock_cmd))
    app.add_handler(CommandHandler("setunlock", setunlock_cmd))
    app.add_handler(MessageHandler(filters.ALL, handle_message))
    app.add_error_handler(error_handler)
    
    # Reload schedules
    for cid_str in list(groups.keys()):
        try:
            schedule_group_jobs(app, int(cid_str))
        except Exception as e:
            logger.warning(f"Failed to reload schedules for {cid_str}: {e}")
    
    logger.info("=" * 50)
    logger.info("KALYUG ESCROW BOT")
    logger.info(f"Owner ID: {OWNER_ID}")
    logger.info("Bot is ready!")
    logger.info("=" * 50)
    
    while True:
        try:
            app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)
        except Exception as e:
            logger.error(f"Polling crashed: {e}")
            time.sleep(5)

if __name__ == "__main__":
    main()
