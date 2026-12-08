import asyncio
import threading

from telegram import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

from hub import RoverHub


def _build_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🔍 Kiểm tra Cửa", callback_data="inspect:front_door"),
            InlineKeyboardButton("🍳 Kiểm tra Bếp", callback_data="inspect:kitchen"),
        ],
        [
            InlineKeyboardButton("🌿 Kiểm tra Ban công", callback_data="inspect:balcony"),
            InlineKeyboardButton("🔄 Kiểm tra Cả nhà", callback_data="inspect_all"),
        ],
        [
            InlineKeyboardButton("🌙 Soi đường Bếp", callback_data="escort:kitchen"),
            InlineKeyboardButton("🏠 Về trạm", callback_data="escort:dock"),
        ],
        [
            InlineKeyboardButton("📸 Chụp ảnh ngay", callback_data="photo"),
            InlineKeyboardButton("🛑 Dừng khẩn cấp", callback_data="stop"),
        ],
    ])


class TelegramBotRunner:
    """Bot Telegram cho người trẻ theo dõi nhà cửa và gửi lời nhắn về loa ở nhà."""

    def __init__(self, token: str, allowed_chat_ids: set[int], hub: RoverHub):
        self.token = token
        self.allowed_chat_ids = allowed_chat_ids
        self.hub = hub
        self._loop: asyncio.AbstractEventLoop | None = None
        self._app: Application | None = None

    def _is_allowed(self, chat_id: int) -> bool:
        return not self.allowed_chat_ids or chat_id in self.allowed_chat_ids

    def start(self) -> None:
        if not self.token:
            return
        threading.Thread(target=self._run_thread, daemon=True).start()

    def _run_thread(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)

        app = Application.builder().token(self.token).post_init(self._post_init).build()
        self._app = app

        app.add_handler(CommandHandler("start", self._cmd_start))
        app.add_handler(CommandHandler("help", self._cmd_start))
        app.add_handler(CommandHandler("control", self._cmd_control))
        app.add_handler(CommandHandler("status", self._cmd_status))
        app.add_handler(CommandHandler("photo", self._cmd_photo))
        app.add_handler(CommandHandler("inspect", self._cmd_inspect))
        app.add_handler(CommandHandler("say", self._cmd_say))
        app.add_handler(CommandHandler("myid", self._cmd_myid))
        app.add_handler(CallbackQueryHandler(self._on_callback))
        app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self._on_plain_text))

        app.run_polling(stop_signals=None)

    def notify(self, text: str, photo: bytes | None = None) -> None:
        if not self._app or not self._loop or not self.allowed_chat_ids:
            return
        for chat_id in self.allowed_chat_ids:
            asyncio.run_coroutine_threadsafe(
                self._send_to(chat_id, text, photo),
                self._loop,
            )

    async def _send_to(self, chat_id: int, text: str, photo: bytes | None) -> None:
        assert self._app is not None
        try:
            if photo:
                await self._app.bot.send_photo(
                    chat_id=chat_id,
                    photo=photo,
                    caption=text,
                    parse_mode="Markdown",
                )
            else:
                await self._app.bot.send_message(
                    chat_id=chat_id,
                    text=text,
                    parse_mode="Markdown",
                )
        except Exception:
            pass

    async def _guard(self, update: Update) -> bool:
        chat_id = update.effective_chat.id if update.effective_chat else 0
        if not self._is_allowed(chat_id):
            if update.message:
                await update.message.reply_text(
                    f"⛔ Chat ID `{chat_id}` chưa được cấp quyền trong ALLOWED_CHAT_IDS.",
                    parse_mode="Markdown",
                )
            return False
        return True

    async def _cmd_myid(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        chat_id = update.effective_chat.id if update.effective_chat else 0
        await update.message.reply_text(f"🆔 Chat ID của bạn là: `{chat_id}`", parse_mode="Markdown")

    async def _post_init(self, app: Application) -> None:
        try:
            await app.bot.set_my_commands([
                BotCommand("start", "Khởi động & xem hướng dẫn"),
                BotCommand("help", "Danh sách lệnh & cách dùng"),
                BotCommand("control", "Mở bảng nút điều khiển nhanh"),
                BotCommand("inspect", "Tuần tra kiểm tra nhà"),
                BotCommand("say", "Phát lời nhắn ra loa ở nhà"),
                BotCommand("photo", "Chụp ảnh hiện trường"),
                BotCommand("status", "Xem trạng thái ESP32 & vị trí"),
                BotCommand("myid", "Xem Chat ID của bạn"),
            ])
        except Exception:
            pass

    async def _cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._guard(update):
            return
        await update.message.reply_text(
            "🤖 *Care & Safety Rover sẵn sàng!*\n"
            "💬 *Chat bình thường (không cần lệnh):* Nhắn bất kỳ câu gì là robot tự đọc to tiếng Việt ra loa ở nhà.\n\n"
            "• `/help` — Xem lại hướng dẫn này\n"
            "• `/control` — Bảng nút điều khiển nhanh\n"
            "• `/inspect` — Kiểm tra cả nhà (hoặc `/inspect kitchen`)\n"
            "• `/say <lời nhắn>` — Phát giọng nói ra loa\n"
            "• `/photo` — Chụp ảnh hiện trường\n"
            "• `/status` — Xem trạng thái cảm biến & vị trí",
            parse_mode="Markdown",
            reply_markup=_build_keyboard(),
        )

    async def _cmd_control(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._guard(update):
            return
        await update.message.reply_text("🎛️ Bảng điều khiển Care Rover:", reply_markup=_build_keyboard())

    async def _cmd_status(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._guard(update):
            return
        st = self.hub.get_snapshot_state()
        esp = st["esp"]
        msg = (
            f"📊 *Trạng thái Care Rover*\n"
            f"• ESP32: `{'Online' if st['espOnline'] else 'Offline'}`\n"
            f"• Chế độ: `{st['mode']}` | Vị trí: `{st['pos']}`\n"
            f"• Thời điểm: `{'Ban đêm 🌙' if esp.get('isNight') else 'Ban ngày ☀️'}` (LDR={esp.get('ldrRaw')})\n"
            f"• Đèn soi sàn: `{'BẬT' if esp.get('lightOn') else 'TẮT'}`\n"
            f"• Khoảng cách sàn: `{esp.get('distanceCm')} cm`"
        )
        await update.message.reply_text(msg, parse_mode="Markdown")

    async def _cmd_photo(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._guard(update):
            return
        photo = self.hub.take_photo("Telegram")
        if photo:
            await update.message.reply_photo(photo=photo, caption="📸 Ảnh trực tiếp từ Care Rover")
        else:
            await update.message.reply_text("⚠️ Không chụp được ảnh.")

    async def _cmd_inspect(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._guard(update):
            return
        args = context.args
        if args:
            room = args[0]
            if self.hub.navigate_to(room, mode="INSPECT", source="Telegram"):
                await update.message.reply_text(f"🔍 Đang cho Rover đi kiểm tra `{room}`...")
            else:
                await update.message.reply_text("⚠️ Tên phòng hợp lệ: `front_door`, `kitchen`, `balcony`, `bedroom`, `dock`.")
        else:
            self.hub.start_inspect_all(source="Telegram")
            await update.message.reply_text("🔄 Đang cho Rover tuần tra kiểm tra toàn bộ ngôi nhà...")

    async def _cmd_say(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._guard(update):
            return
        text = " ".join(context.args).strip()
        if not text:
            await update.message.reply_text("Ví dụ: `/say Mẹ ơi tối nay con về ăn cơm nhé`", parse_mode="Markdown")
            return
        self.hub.say_from_family(text, sender="Telegram")
        await update.message.reply_text(f"🔊 Đã gửi lời nhắn phát ra loa ở nhà:\n\"{text}\"")

    async def _on_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        await query.answer()
        chat_id = update.effective_chat.id if update.effective_chat else 0
        if not self._is_allowed(chat_id):
            return

        data = query.data or ""
        if data == "inspect_all":
            self.hub.start_inspect_all(source="Telegram")
            await query.edit_message_text("🔄 Đang tuần tra kiểm tra cả nhà...", reply_markup=_build_keyboard())
        elif data.startswith("inspect:"):
            room = data.split(":", 1)[1]
            self.hub.navigate_to(room, mode="INSPECT", source="Telegram")
            await query.edit_message_text(f"🔍 Đang đi kiểm tra `{room}`...", reply_markup=_build_keyboard())
        elif data.startswith("escort:"):
            room = data.split(":", 1)[1]
            self.hub.navigate_to(room, mode="ESCORT", source="Telegram")
            await query.edit_message_text(f"🌙 Đang soi đường tới `{room}`...", reply_markup=_build_keyboard())
        elif data == "photo":
            photo = self.hub.take_photo("Telegram")
            if photo and update.effective_chat:
                await context.bot.send_photo(chat_id=update.effective_chat.id, photo=photo, caption="📸 Ảnh hiện tại")
        elif data == "stop":
            self.hub.stop_robot()
            await query.edit_message_text("🛑 Đã dừng Rover.", reply_markup=_build_keyboard())

    async def _on_plain_text(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._guard(update):
            return
        if not update.message or not update.message.text:
            return
        text = update.message.text.strip()
        if not text:
            return
        self.hub.say_from_family(text, sender="Telegram")
        await update.message.reply_text(f"🔊 Đã phát ra loa ở nhà:\n\"{text}\"")
