#!/usr/bin/env bash
# Управление ботом-переводчиком.
#
#   ./run.sh            — запустить (если уже запущен — сообщит об этом)
#   ./run.sh start      — запустить в фоне
#   ./run.sh stop       — остановить
#   ./run.sh restart    — перезапустить
#   ./run.sh status     — работает ли бот (и его PID)
#   ./run.sh logs       — показать последние строки лога
#   ./run.sh fg         — запустить в текущем окне (Ctrl+C — стоп)

set -euo pipefail

cd "$(dirname "$(readlink -f "$0")")"

VENV=".venv"
PY="$VENV/bin/python"
PID_FILE="bot.pid"
LOG_FILE="bot.log"
PROC_PATTERN='^([^ ]*/)?\.venv/bin/python bot\.py$'

ensure_env() {
    if [ ! -x "$PY" ]; then
        echo "Создаю окружение и ставлю зависимости..."
        python3 -m venv "$VENV"
        "$VENV/bin/pip" install -q -r requirements.txt
    fi
}

find_pid() {
    if [ -f "$PID_FILE" ]; then
        local pid
        pid="$(cat "$PID_FILE" 2>/dev/null || true)"
        if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
            echo "$pid"
            return 0
        fi
    fi
    # Бот мог быть запущен вручную/старым способом — найдём процесс.
    local pid
    pid="$(pgrep -f "$PROC_PATTERN" | head -n1 || true)"
    if [ -n "$pid" ]; then
        echo "$pid" > "$PID_FILE"
        echo "$pid"
        return 0
    fi
    rm -f "$PID_FILE"
    return 1
}

start() {
    ensure_env

    local pid
    if pid="$(find_pid)"; then
        echo "Бот уже запущен (PID $pid)."
        return 0
    fi

    nohup setsid "$PY" bot.py >> "$LOG_FILE" 2>&1 &
    echo $! > "$PID_FILE"
    sleep 1

    if pid="$(find_pid)"; then
        echo "Бот запущен (PID $pid). Лог: $LOG_FILE"
    else
        echo "Не удалось запустить бота. Смотрите $LOG_FILE" >&2
        exit 1
    fi
}

stop() {
    local pid
    if pid="$(find_pid)"; then
        kill "$pid" 2>/dev/null || true
        for _ in 1 2 3 4 5; do
            kill -0 "$pid" 2>/dev/null || break
            sleep 0.5
        done
        kill -0 "$pid" 2>/dev/null && kill -9 "$pid" 2>/dev/null || true
        rm -f "$PID_FILE"
        echo "Бот остановлен (PID $pid)."
    else
        echo "Бот не запущен."
    fi
}

status() {
    local pid
    if pid="$(find_pid)"; then
        echo "Бот работает (PID $pid)."
    else
        echo "Бот не запущен."
        return 1
    fi
}

logs() {
    if [ -f "$LOG_FILE" ]; then
        tail -n "${1:-30}" "$LOG_FILE"
    else
        echo "Лога пока нет ($LOG_FILE)."
    fi
}

foreground() {
    ensure_env
    if pid="$(find_pid)"; then
        echo "Бот уже запущен в фоне (PID $pid). Остановите: ./run.sh stop" >&2
        exit 1
    fi
    exec "$PY" bot.py
}

case "${1:-start}" in
    start)   start ;;
    stop)    stop ;;
    restart) stop; start ;;
    status)  status ;;
    logs)    logs "${2:-30}" ;;
    fg)      foreground ;;
    *)
        echo "Использование: $0 [start|stop|restart|status|logs [N]|fg]" >&2
        exit 2
        ;;
esac
