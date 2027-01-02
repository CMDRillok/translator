# Часть плагина exteraGram. Собирается вместе с translator.py скриптом build_plugin.py.
#
# Что делает:
#   1. Долгое нажатие на кнопку отправки -> пункт «Отправить на языке ксепома»:
#      берёт текст из поля ввода, переводит русский -> вымышленный и отправляет.
#   2. Долгое нажатие на сообщение -> пункт «Перевести с языка ксепома»:
#      переводит текст сообщения обратно на русский и показывает в диалоге.

import traceback

from android_utils import R, copy_to_clipboard, log
from base_plugin import BasePlugin, MenuItemData, MenuItemType, MethodHook
from client_utils import get_last_fragment
from hook_utils import find_class, get_private_field
from org.telegram.messenger import R as R_tg
from ui.alert import AlertDialogBuilder
from ui.bulletin import BulletinHelper

__id__ = "ksepom_translator"
__name__ = "Язык ксепома"
__description__ = (
    "Перевод на язык ксепома прямо из чата.\n\n"
    "• Долгое нажатие на кнопку отправки → «Отправить на языке ксепома» — "
    "текст из поля ввода переводится и отправляется.\n"
    "• Долгое нажатие на сообщение → «Перевести с языка ксепома» — "
    "обратный перевод на русский."
)
__author__ = "@CMDRillok"
__version__ = "1.0.0"
__icon__ = "exteraPlugins/1"
__app_version__ = ">=12.5.1"
__sdk_version__ = ">=1.4.4.3"

SEND_ITEM_TEXT = "Отправить на языке ксепома"
BACK_ITEM_TEXT = "Перевести с языка ксепома"
BACK_DIALOG_TITLE = "Перевод с языка ксепома"


def _translate_back(text: str) -> str:
    """Обратный перевод: снимает начальный маркер, если он есть."""
    reverse, body = split_direction(text)
    return translate_fictional_to_ru(body if reverse else text)


def _message_text(message) -> str:
    """Текст сообщения MessageObject (или пустая строка)."""
    if message is None:
        return ""
    try:
        value = message.messageText
    except Exception:
        value = None
    if value is not None:
        try:
            text = value.toString()
        except Exception:
            text = str(value)
        if text and text.strip():
            return text
    try:
        owner = message.messageOwner
        if owner is not None and owner.message:
            return str(owner.message)
    except Exception:
        pass
    return ""


def _show_error(fragment, text: str) -> None:
    try:
        BulletinHelper.show_error(text, fragment)
    except Exception:
        try:
            BulletinHelper.show_error(text)
        except Exception:
            pass


def _find_activity(context, fragment):
    activity = None
    try:
        activity = context.get("context")
    except Exception:
        activity = None
    if activity is None and fragment is not None:
        try:
            activity = fragment.getParentActivity()
        except Exception:
            activity = None
    return activity


class _SendPreviewHook(MethodHook):
    """Хук на MessageSendPreview.setItemOptions(ItemOptions)."""

    def __init__(self, plugin: "KsepomTranslatorPlugin") -> None:
        self._plugin = plugin

    def before_hooked_method(self, param) -> None:
        try:
            self._plugin.inject_send_item(param)
        except Exception:
            log("ksepom_translator: inject_send_item error:\n" + traceback.format_exc())


class KsepomTranslatorPlugin(BasePlugin):
    def __init__(self) -> None:
        super().__init__()
        self._hooks = []
        self._icon_res = 0

    def on_plugin_load(self) -> None:
        try:
            self._icon_res = int(getattr(R_tg.drawable, "outline_ai_translate2", 0))
        except Exception:
            self._icon_res = 0

        self.add_menu_item(
            MenuItemData(
                menu_type=MenuItemType.MESSAGE_CONTEXT_MENU,
                text=BACK_ITEM_TEXT,
                icon="outline_ai_translate2",
                on_click=self._on_translate_back,
                priority=10,
            )
        )

        preview_cls = find_class("org.telegram.ui.MessageSendPreview")
        options_cls = find_class("org.telegram.ui.Components.ItemOptions")
        if preview_cls is not None and options_cls is not None:
            try:
                method = preview_cls.getDeclaredMethod("setItemOptions", options_cls)
                method.setAccessible(True)
                unhook = self.hook_method(method, _SendPreviewHook(self), priority=10)
                if unhook is not None:
                    self._hooks.append(unhook)
                else:
                    self.log("Не удалось повесить хук на setItemOptions")
            except Exception:
                self.log("Ошибка хука setItemOptions: " + traceback.format_exc())
        else:
            self.log("Не найдены MessageSendPreview / ItemOptions — пункт отправки недоступен")

        self.log("Плагин загружен")

    def on_plugin_unload(self) -> None:
        for unhook in self._hooks:
            try:
                self.unhook_method(unhook)
            except Exception:
                pass
        self._hooks.clear()

    # ------------------------------------------------------------------
    # Отправка на языке ксепома (долгое нажатие на кнопку отправки)
    # ------------------------------------------------------------------

    def inject_send_item(self, param) -> None:
        args = param.args
        options = args[0] if args else None
        preview = param.thisObject
        if options is None or preview is None:
            return

        fragment = get_last_fragment()
        if fragment is None:
            return
        try:
            class_name = fragment.getClass().getName()
        except Exception:
            return
        if not class_name.endswith(".ChatActivity"):
            return

        enter_view = get_private_field(fragment, "chatActivityEnterView")
        if enter_view is None:
            return

        # Пункт нужен только для превью из поля ввода этого ChatActivity.
        current_preview = None
        try:
            current_preview = enter_view.messageSendPreview
        except Exception:
            current_preview = get_private_field(enter_view, "messageSendPreview")
        if current_preview is not None and current_preview is not preview:
            try:
                if not current_preview.equals(preview):
                    return
            except Exception:
                return

        edit_field = None
        try:
            edit_field = enter_view.getEditField()
        except Exception:
            edit_field = None
        if edit_field is None:
            return
        try:
            text = edit_field.getText().toString()
        except Exception:
            return
        if not text or not text.strip():
            return

        runnable = R(
            lambda: self._send_translated(preview, fragment, enter_view, edit_field)
        )
        options.add(self._icon_res, SEND_ITEM_TEXT, runnable)

    def _send_translated(self, preview, fragment, enter_view, edit_field) -> None:
        try:
            try:
                preview.dismiss(False)
            except Exception:
                pass
            try:
                raw = edit_field.getText().toString()
            except Exception:
                raw = ""
            if not raw or not raw.strip():
                _show_error(fragment, "Поле ввода пустое")
                return

            translated = translate_ru_to_fictional(raw)
            if not translated or not translated.strip():
                _show_error(fragment, "Не удалось перевести текст")
                return

            # Подменяем текст в поле ввода и отправляем штатным способом —
            # так сохраняются ответ на сообщение, редактирование и т.п.
            edit_field.setText(translated)
            try:
                edit_field.setSelection(edit_field.getText().length())
            except Exception:
                pass

            sent = enter_view.sendMessage()
            if sent is False:
                _show_error(fragment, "Не удалось отправить сообщение")
        except Exception:
            log("ksepom_translator: send error:\n" + traceback.format_exc())
            _show_error(fragment, "Ошибка при отправке перевода")

    # ------------------------------------------------------------------
    # Обратный перевод (долгое нажатие на сообщение)
    # ------------------------------------------------------------------

    def _on_translate_back(self, context) -> None:
        try:
            message = None
            try:
                message = context.get("message")
            except Exception:
                message = None
            fragment = None
            try:
                fragment = context.get("fragment")
            except Exception:
                fragment = None
            if fragment is None:
                fragment = get_last_fragment()

            text = _message_text(message)
            if not text.strip():
                _show_error(fragment, "В сообщении нет текста для перевода")
                return

            translated = _translate_back(text)
            activity = _find_activity(context, fragment)
            if activity is None:
                _show_error(fragment, "Нет активного окна для показа перевода")
                return

            builder = AlertDialogBuilder(activity)
            builder.set_title(BACK_DIALOG_TITLE)
            builder.set_message(translated)

            def on_copy(bld, which):
                copy_to_clipboard(translated)
                bld.dismiss()

            def on_close(bld, which):
                bld.dismiss()

            builder.set_positive_button("Скопировать", on_copy)
            builder.set_negative_button("Закрыть", on_close)
            builder.create()
            builder.set_cancelable(True)
            builder.show()
        except Exception:
            log("ksepom_translator: translate back error:\n" + traceback.format_exc())
            try:
                _show_error(get_last_fragment(), "Ошибка обратного перевода")
            except Exception:
                pass
