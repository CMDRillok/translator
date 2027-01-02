# Часть плагина exteraGram. Собирается вместе с translator.py скриптом build_plugin.py.
#
# Что делает:
#   1. Долгое нажатие на кнопку отправки -> пункт «Отправить на языке ксепома»:
#      берёт текст из поля ввода, переводит русский -> вымышленный и отправляет.
#   2. Запасной пункт там же в меню чата (⋮ -> Плагины -> «Отправить на языке ксепома»).
#   3. Долгое нажатие на сообщение -> пункт «Перевести с языка ксепома»:
#      переводит на русский только фрагмент от с42б/мх до ХжХ (русский текст
#      вокруг остаётся как есть) и показывает результат в диалоге.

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
    "• Меню чата ⋮ → Плагины → «Отправить на языке ксепома» — то же самое, "
    "запасной вариант.\n"
    "• Долгое нажатие на сообщение → «Перевести с языка ксепома» — "
    "обратный перевод на русский (фрагмент от с42б/мх до ХжХ)."
)
__author__ = "@CMDRillok"
__version__ = "1.1.0"
__icon__ = "exteraPlugins/1"
__app_version__ = ">=12.5.1"
__sdk_version__ = ">=1.4.4.3"

SEND_ITEM_TEXT = "Отправить на языке ксепома"
BACK_ITEM_TEXT = "Перевести с языка ксепома"
BACK_DIALOG_TITLE = "Перевод с языка ксепома"
ICON_NAME = "outline_ai_translate2"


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


def _context_get(context, key):
    if context is None:
        return None
    try:
        return context.get(key)
    except Exception:
        return None


def _find_activity(context, fragment):
    activity = _context_get(context, "context")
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
        self._logged = set()

    def _log_once(self, key: str, message: str) -> None:
        if key in self._logged:
            return
        self._logged.add(key)
        self.log(message)

    def on_plugin_load(self) -> None:
        try:
            self._icon_res = int(getattr(R_tg.drawable, ICON_NAME, 0))
        except Exception:
            self._icon_res = 0

        # Обратный перевод: долгое нажатие на сообщение.
        self.add_menu_item(
            MenuItemData(
                menu_type=MenuItemType.MESSAGE_CONTEXT_MENU,
                text=BACK_ITEM_TEXT,
                icon=ICON_NAME,
                on_click=self._on_translate_back,
                priority=10,
            )
        )

        # Запасной пункт отправки: меню чата (⋮ -> Плагины), работает без хуков.
        self.add_menu_item(
            MenuItemData(
                menu_type=MenuItemType.CHAT_ACTION_MENU,
                text=SEND_ITEM_TEXT,
                icon=ICON_NAME,
                on_click=self._on_chat_action_send,
                priority=10,
            )
        )

        # Основной пункт отправки: меню долгого нажатия на кнопку отправки.
        preview_cls = find_class("org.telegram.ui.MessageSendPreview")
        if preview_cls is None:
            self.log("Класс MessageSendPreview не найден — остаётся пункт в меню чата")
        else:
            try:
                unhooks = self.hook_all_methods(
                    preview_cls, "setItemOptions", _SendPreviewHook(self), priority=10
                )
                if unhooks:
                    self._hooks.extend(unhooks)
                    self.log(f"Хук setItemOptions установлен ({len(unhooks)})")
                else:
                    self.log("Не удалось повесить хук на setItemOptions")
            except Exception:
                self.log("Ошибка хука setItemOptions: " + traceback.format_exc())

        self.log("Плагин загружен")

    def on_plugin_unload(self) -> None:
        for unhook in self._hooks:
            try:
                self.unhook_method(unhook)
            except Exception:
                pass
        self._hooks.clear()

    # ------------------------------------------------------------------
    # Отправка на языке ксепома
    # ------------------------------------------------------------------

    def inject_send_item(self, param) -> None:
        args = param.args
        options = args[0] if args else None
        preview = param.thisObject
        if options is None or preview is None:
            return

        fragment = get_last_fragment()
        if fragment is None:
            self._log_once("inject_no_fragment", "inject: нет активного фрагмента")
            return
        try:
            class_name = fragment.getClass().getName()
        except Exception:
            return
        if not class_name.endswith(".ChatActivity"):
            self._log_once("inject_not_chat", f"inject: фрагмент не ChatActivity ({class_name})")
            return

        enter_view = get_private_field(fragment, "chatActivityEnterView")
        if enter_view is None:
            self._log_once("inject_no_enter", "inject: chatActivityEnterView не найден")
            return
        try:
            edit_field = enter_view.getEditField()
        except Exception:
            edit_field = None
        if edit_field is None:
            self._log_once("inject_no_edit", "inject: поле ввода не найдено")
            return
        try:
            text = edit_field.getText().toString()
        except Exception:
            return
        if not text or not text.strip():
            # Пустое поле — пункт не показываем.
            return

        try:
            runnable = R(lambda: self._on_preview_item(preview, fragment))
            options.add(self._icon_res, SEND_ITEM_TEXT, runnable)
            self._log_once("inject_ok", "Пункт «Отправить на языке ксепома» добавлен в меню отправки")
        except Exception:
            self.log("inject: ошибка добавления пункта:\n" + traceback.format_exc())

    def _on_preview_item(self, preview, fragment) -> None:
        try:
            preview.dismiss(False)
        except Exception:
            pass
        self._translate_and_send_input(fragment)

    def _on_chat_action_send(self, context) -> None:
        try:
            fragment = _context_get(context, "fragment")
            if fragment is None:
                fragment = get_last_fragment()
            if fragment is None:
                return
            self._translate_and_send_input(fragment)
        except Exception:
            log("ksepom_translator: chat action send error:\n" + traceback.format_exc())

    def _translate_and_send_input(self, fragment) -> None:
        try:
            enter_view = get_private_field(fragment, "chatActivityEnterView")
            if enter_view is None:
                _show_error(fragment, "Не нашёл поле ввода")
                return
            edit_field = enter_view.getEditField()
            if edit_field is None:
                _show_error(fragment, "Не нашёл поле ввода")
                return
            try:
                raw = edit_field.getText().toString()
            except Exception:
                raw = ""
            if not raw or not raw.strip():
                _show_error(fragment, "Сначала напечатайте текст")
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
        fragment = None
        try:
            message = _context_get(context, "message")
            fragment = _context_get(context, "fragment")
            if fragment is None:
                fragment = get_last_fragment()

            text = _message_text(message)
            if not text.strip():
                _show_error(fragment, "В сообщении нет текста для перевода")
                return
            if not _has_fictional_segment(text):
                _show_error(fragment, "Не нашёл текст на языке ксепома (нужен маркер с42б/мх … ХжХ)")
                return

            translated = translate_fictional_segments(text)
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
                _show_error(fragment or get_last_fragment(), "Ошибка обратного перевода")
            except Exception:
                pass
