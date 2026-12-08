"""Telegram bot: điều khiển giá camera, bật/tắt webcam, chụp ảnh, nhận cảnh báo chuyển động."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Awaitable, Callable

from telegram import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatAction
from telegram.error import BadRequest
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

from hub import RobotHub

log = logging.getLogger(__name__)

STEP_DEG = 15
Handler = Callable[[Update, ContextTypes.DEFAULT_TYPE], Awaitable[None]]

HELP_TEXT = (
    "📷 Bot điều khiển camera giám sát (ESP32 + Wokwi)\n\n"
    "/control – bảng nút điều khiển\n"
    "/status – xem trạng thái\n"
    "/photo – chụp ảnh gửi về đây\n"
    "/cam_on, /cam_off – bật/tắt camera\n"
    "/arm, /disarm – bật/tắt báo động chuyển động\n"
    "/patrol – bật/tắt tuần tra tự động\n"
    "/track – bật/tắt tự bám mục tiêu (OpenCV)\n"
    "/pan 0-180 – xoay ngang tới góc\n"
    "/tilt 20-160 – xoay dọc tới góc\n"
    "/center – về giữa\n"
    "/myid – xem chat ID của bạn"
)

COMMANDS = [
    BotCommand("control", "Bảng nút điều khiển"),
    BotCommand("status", "Xem trạng thái"),
    BotCommand("photo", "Chụp ảnh"),
    BotCommand("cam_on", "Bật camera"),
    BotCommand("cam_off", "Tắt camera"),
    BotCommand("arm", "Bật báo động"),
    BotCommand("disarm", "Tắt báo động"),
    BotCommand("patrol", "Bật/tắt tuần tra tự động"),
    BotCommand("track", "Bật/tắt tự bám mục tiêu"),
    BotCommand("pan", "Xoay ngang: /pan 120"),
    BotCommand("tilt", "Xoay dọc: /tilt 60"),
    BotCommand("center", "Về giữa"),
    BotCommand("help", "Hướng dẫn"),
]


def format_status(st: dict[str, Any]) -> str:
    cam_line = {
        "webcam": "BẬT (webcam laptop)",
        "ipcam": "BẬT (camera điện thoại IP)",
        "simulated": "BẬT (hình mô phỏng – không thấy webcam)",
    }.get(st.get("cameraSource", "off"), "TẮT")

    if not st.get("online"):
        return (
            "⚠️ Chưa kết nối được ESP32.\n"
            "Hãy mở Wokwi và bấm Play cho lesson-03.\n"
            f"Camera: {cam_line}"
        )

    pan = st.get("targetPan", st.get("pan"))
    tilt = st.get("targetTilt", st.get("tilt"))
    return (
        "🤖 Trạng thái camera giám sát\n"
        f"• Góc: Pan {pan}° | Tilt {tilt}°\n"
        f"• Camera: {cam_line}\n"
        f"• Báo động: {'BẬT 🛡' if st.get('armed') else 'TẮT'} | Tuần tra: {'BẬT 🔄' if st.get('patrol') else 'TẮT'} | Bám mục tiêu: {'BẬT 🎯' if st.get('tracking') else 'TẮT'}\n"
        f"• Cảm biến PIR: {'ĐANG có chuyển động 🚨' if st.get('motion') else 'yên tĩnh'}\n"
        f"• Tổng số lần chuyển động: {st.get('motionCount', 0)}"
    )


def control_keyboard(st: dict[str, Any]) -> InlineKeyboardMarkup:
    cam_label = "📷 Tắt cam" if st.get("camOnPc") else "📷 Bật cam"
    arm_label = "🛡 Tắt báo động" if st.get("armed") else "🛡 Bật báo động"
    patrol_label = "🔄 Tắt tuần tra" if st.get("patrol") else "🔄 Tuần tra"
    track_label = "🎯 Tắt bám" if st.get("tracking") else "🎯 Bám mục tiêu"
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("⬆️", callback_data="mv:U")],
            [
                InlineKeyboardButton("⬅️", callback_data="mv:L"),
                InlineKeyboardButton("🎯", callback_data="center"),
                InlineKeyboardButton("➡️", callback_data="mv:R"),
            ],
            [InlineKeyboardButton("⬇️", callback_data="mv:D")],
            [InlineKeyboardButton("📸 Chụp ảnh", callback_data="photo")],
            [
                InlineKeyboardButton(cam_label, callback_data="cam"),
                InlineKeyboardButton(arm_label, callback_data="arm"),
            ],
            [
                InlineKeyboardButton(patrol_label, callback_data="patrol"),
                InlineKeyboardButton(track_label, callback_data="track"),
            ],
        ]
    )


class TelegramBot:
    def __init__(
        self,
        token: str,
        hub: RobotHub,
        allowed_chat_ids: list[int],
        alert_cooldown_sec: float = 10.0,
    ) -> None:
        self.hub = hub
        self.allowed = set(allowed_chat_ids)
        self.alert_cooldown = alert_cooldown_sec
        self._last_alert_at = 0.0
        self._loop: asyncio.AbstractEventLoop | None = None

        self.app = Application.builder().token(token).post_init(self._post_init).build()
        self.app.add_handler(CommandHandler("myid", self._myid))

        guarded: dict[str, Handler] = {
            "start": self._help,
            "help": self._help,
            "control": self._control,
            "status": self._status,
            "photo": self._photo,
            "cam_on": self._cam_on,
            "cam_off": self._cam_off,
            "arm": self._arm,
            "disarm": self._disarm,
            "patrol": self._patrol,
            "track": self._track,
            "center": self._center,
            "pan": self._pan,
            "tilt": self._tilt,
        }
        for name, handler in guarded.items():
            self.app.add_handler(CommandHandler(name, self._guard(handler)))
        self.app.add_handler(CallbackQueryHandler(self._guard(self._on_button)))

    def run(self) -> None:
        log.info("Telegram bot đang chạy (long polling)...")
        self.app.run_polling(allowed_updates=Update.ALL_TYPES)

    async def _post_init(self, app: Application) -> None:
        self._loop = asyncio.get_running_loop()
        self.hub.add_motion_listener(self._on_motion_threadsafe)
        await app.bot.set_my_commands(COMMANDS)

    # -------------------------------------------------------------- security
    def _guard(self, handler: Handler) -> Handler:
        async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
            chat = update.effective_chat
            if chat is not None and chat.id in self.allowed:
                await handler(update, context)
                return
            chat_id = chat.id if chat else "?"
            log.warning("Từ chối chat %s (chưa có trong ALLOWED_CHAT_IDS)", chat_id)
            if update.callback_query:
                await update.callback_query.answer("Bạn chưa có quyền", show_alert=True)
            if update.effective_message:
                await update.effective_message.reply_text(
                    "⛔ Bạn chưa có quyền điều khiển bot này.\n"
                    f"Chat ID của bạn: {chat_id}\n"
                    "Thêm số này vào ALLOWED_CHAT_IDS trong bridge/.env rồi chạy lại app."
                )

        return wrapper

    async def _myid(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await update.effective_message.reply_text(f"Chat ID của bạn: {update.effective_chat.id}")

    # -------------------------------------------------------------- commands
    async def _reply_status(self, update: Update, prefix: str = "") -> None:
        st = self.hub.status()
        text = f"{prefix}\n\n{format_status(st)}" if prefix else format_status(st)
        await update.effective_message.reply_text(text, reply_markup=control_keyboard(st))

    async def _help(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await update.effective_message.reply_text(HELP_TEXT)

    async def _control(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._reply_status(update)

    async def _status(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._reply_status(update)

    async def _photo(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._send_photo(update.effective_chat.id, context, "📸 Ảnh chụp theo yêu cầu")

    async def _run_action(self, update: Update, fn: Callable[..., tuple[bool, Any]], *args: Any,
                          ok_text: str, **kwargs: Any) -> None:
        ok, res = await asyncio.to_thread(fn, *args, **kwargs)
        await self._reply_status(update, ok_text if ok else f"❌ {res}")

    async def _cam_on(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._run_action(update, self.hub.set_camera, True, ok_text="✅ Đã bật camera")

    async def _cam_off(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._run_action(update, self.hub.set_camera, False, ok_text="✅ Đã tắt camera")

    async def _arm(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._run_action(update, self.hub.set_armed, True, ok_text="🛡 Đã bật báo động")

    async def _disarm(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._run_action(update, self.hub.set_armed, False, ok_text="Đã tắt báo động")

    async def _patrol(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        nxt = not bool(self.hub.status().get("patrol"))
        await self._run_action(update, self.hub.set_patrol, nxt, ok_text="🔄 Đã bật tuần tra" if nxt else "Đã tắt tuần tra")

    async def _track(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        nxt = not bool(self.hub.tracking_on)
        await self._run_action(update, self.hub.set_tracking, nxt, ok_text="🎯 Đã bật tự bám mục tiêu" if nxt else "Đã tắt tự bám mục tiêu")

    async def _center(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._run_action(update, self.hub.center, ok_text="🎯 Đã đưa camera về giữa")

    async def _angle_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE,
                             key: str, lo: int, hi: int) -> None:
        try:
            value = int(context.args[0])
        except (IndexError, ValueError):
            await update.effective_message.reply_text(f"Cách dùng: /{key} <{lo}-{hi}>, ví dụ /{key} {(lo + hi) // 2}")
            return
        await self._run_action(update, self.hub.move, ok_text=f"✅ Đã xoay {key} tới {value}°", **{key: value})

    async def _pan(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._angle_command(update, context, "pan", 0, 180)

    async def _tilt(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._angle_command(update, context, "tilt", 20, 160)

    # --------------------------------------------------------------- buttons
    async def _on_button(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        data = query.data or ""
        try:
            await query.answer("Đang chụp..." if data == "photo" else None)
        except BadRequest:
            pass  # query quá hạn nếu user bấm dồn hoặc bot mới khởi động lại

        if data == "photo":
            await self._send_photo(query.message.chat_id, context, "📸 Ảnh chụp theo yêu cầu")
            return

        moves = {"mv:L": (-STEP_DEG, 0), "mv:R": (STEP_DEG, 0), "mv:U": (0, STEP_DEG), "mv:D": (0, -STEP_DEG)}
        if data in moves:
            dpan, dtilt = moves[data]
            ok, res = await asyncio.to_thread(self.hub.move, dpan=dpan, dtilt=dtilt)
        elif data == "center":
            ok, res = await asyncio.to_thread(self.hub.center)
        elif data == "cam":
            ok, res = await asyncio.to_thread(self.hub.set_camera, not self.hub.camera.is_on)
        elif data == "arm":
            ok, res = await asyncio.to_thread(self.hub.set_armed, not self.hub.status().get("armed"))
        elif data == "patrol":
            ok, res = await asyncio.to_thread(self.hub.set_patrol, not self.hub.status().get("patrol"))
        elif data == "track":
            ok, res = await asyncio.to_thread(self.hub.set_tracking, not self.hub.tracking_on)
        else:
            ok, res = False, "Nút không hợp lệ"

        st = self.hub.status()
        prefix = "" if ok else f"❌ {res}\n\n"
        try:
            await query.edit_message_text(prefix + format_status(st), reply_markup=control_keyboard(st))
        except BadRequest:
            pass  # nội dung không đổi -> Telegram báo "message is not modified"

    # ----------------------------------------------------------------- photo
    async def _send_photo(self, chat_id: int, context: ContextTypes.DEFAULT_TYPE, caption: str) -> None:
        await context.bot.send_chat_action(chat_id, ChatAction.UPLOAD_PHOTO)
        try:
            data = await asyncio.to_thread(self.hub.snapshot, "telegram")
        except Exception as exc:
            log.exception("Chụp ảnh lỗi")
            await context.bot.send_message(chat_id, f"❌ Không chụp được ảnh: {exc}")
            return
        await context.bot.send_photo(chat_id, photo=data, caption=caption)

    # ---------------------------------------------------------- motion alert
    def _on_motion_threadsafe(self, event: dict[str, Any]) -> None:
        """Gọi từ thread poller của hub -> chuyển sang event loop của bot."""
        if self._loop is not None:
            asyncio.run_coroutine_threadsafe(self._send_motion_alert(event), self._loop)

    async def _send_motion_alert(self, event: dict[str, Any]) -> None:
        now = time.monotonic()
        if now - self._last_alert_at < self.alert_cooldown:
            log.info("Bỏ qua cảnh báo (đang trong thời gian chờ %.0fs)", self.alert_cooldown)
            return
        self._last_alert_at = now

        src = event.get("source", f"PIR #{event.get('seq')}")
        caption = f"🚨 Phát hiện chuyển động ({src}) lúc {event['time']}"
        try:
            data: bytes | None = await asyncio.to_thread(self.hub.snapshot, "motion")
        except Exception:
            log.exception("Chụp ảnh cảnh báo lỗi")
            data = None

        for chat_id in self.allowed:
            try:
                if data:
                    await self.app.bot.send_photo(chat_id, photo=data, caption=caption)
                else:
                    await self.app.bot.send_message(chat_id, caption)
            except Exception:
                log.exception("Gửi cảnh báo tới %s lỗi", chat_id)
