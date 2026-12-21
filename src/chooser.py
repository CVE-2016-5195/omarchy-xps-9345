"""Keyboard controls for the Dell USB console. Only action IDs go to stdout."""
import calendar
import os
import select
import sys
import time
from contextlib import contextmanager
from datetime import datetime

if os.name == 'posix':
    import termios
    import tty

CLEAR = '\033[0m\033[2J\033[H'
RESET = '\033[0m'
TITLE = '\033[1;36m'
WARN = '\033[1;33m'
ACTIVE = '\033[30;46m'


def show(text):
    sys.stderr.write(text)
    sys.stderr.flush()


@contextmanager
def controls():
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd, termios.TCSAFLUSH)
        termios.tcflush(fd, termios.TCIFLUSH)
        show('\033[?25l')
        yield
    finally:
        termios.tcsetattr(fd, termios.TCSAFLUSH, old)
        show(RESET + '\033[?25h')


def key():
    fd = sys.stdin.fileno()
    c = os.read(fd, 1)
    if not c:
        raise EOFError
    if c in (b'\n', b'\r'):
        return 'enter'
    if c != b'\x1b':
        return None
    if not select.select([fd], [], [], 0.12)[0]:
        return 'esc'
    if os.read(fd, 1) not in (b'[', b'O'):
        return 'esc'
    if select.select([fd], [], [], 0.12)[0]:
        return {b'A':'up', b'B':'down', b'C':'right', b'D':'left'}.get(os.read(fd, 1))
    return 'esc'


def header(title):
    return (CLEAR + '\n  ' + TITLE + 'OMARCHY' + RESET + '    Dell XPS 13 9345    /    64 GB\n'
            + '  ' + '-' * 62 + '\n\n  ' + TITLE + title + RESET + '\n\n')


def menu(title, info, options, escape):
    selected = 0
    with controls():
        while True:
            lines = [header(title) + info + '\n']
            for i, (_, label) in enumerate(options):
                if i == selected:
                    lines.append('  ' + ACTIVE + (' > ' + label).ljust(61) + RESET)
                else:
                    lines.append('     ' + label)
            lines.append('\n  Up / Down    Choose        Enter    Select' +
                         ('        Esc    Back' if escape else '') + '\n')
            show('\n'.join(lines))
            k = key()
            if k == 'up':
                selected = max(0, selected - 1)
            elif k == 'down':
                selected = min(len(options) - 1, selected + 1)
            elif k == 'esc' and escape:
                return escape
            elif k == 'enter':
                return options[selected][0]


def home(ready=False):
    return menu('Choose an action',
                '  The internal SSD is read-only. Plug in the charger.\n'
                '  Keep the USB connected. The keyboard layout is German.\n\n'
                '  Installation starts only after a separate erase decision.\n',
                [('install', 'Resume setup at password verification' if ready else 'Set up Omarchy'),
                 ('rescue', 'Recover an existing Omarchy installation (read-only)'),
                 ('restart', 'Restart without installing')], None)


def visible_password(title, instruction, label, error=''):
    """Echo just this entry on the local terminal. Clear it on every exit."""
    fd = sys.stdin.fileno()
    if not os.isatty(fd) or not sys.stderr.isatty():
        raise RuntimeError('Disk password entry needs the local console.')
    old = termios.tcgetattr(fd)
    mode = old.copy()
    mode[3] |= termios.ICANON | termios.ECHO | termios.ECHOE | termios.ECHOCTL
    try:
        termios.tcsetattr(fd, termios.TCSAFLUSH, mode)
        show(header('2 / 3    ' + title) +
             '  ' + WARN + 'Visible while typing. Keep this screen private.' + RESET + '\n'
             '  German keyboard layout. The internal SSD is still read-only.\n\n'
             '  ' + instruction + '\n'
             '  Enter submits the line. An empty line goes back.\n\n' +
             ('  ' + WARN + error + RESET + '\n\n' if error else '') +
             '  ' + label + '    ')
        line = os.read(fd, 4096)
        if not line.endswith(b'\n'):
            return ''
        return line[:-1].decode('utf-8')
    finally:
        termios.tcsetattr(fd, termios.TCSAFLUSH, old)
        show(CLEAR + '\033[3J')


def final_choice():
    # A new screen always opens on the non-destructive option.
    return menu('3 / 3    Review before installing',
                '  Internal drive    Samsung SSD 990 EVO Plus 2TB\n'
                '  New system        Omarchy with LUKS disk encryption\n'
                '  First login       Review the accounts in your own image\n\n'
                '  ' + WARN + 'Erasing deletes Windows, recovery and ALL data on the SSD.' + RESET + '\n'
                '  All four partitions will be lost. This cannot be undone.\n'
                '  Check your backup and AC power before proceeding.\n',
                [('cancel', 'Keep Windows and return to the menu'),
                 ('erase', 'Erase the entire Samsung SSD and install Omarchy')], 'cancel')


def finish():
    # Keep errors and successful completion details on screen.
    actions = [('stay', 'Stay here'), ('restart', 'Restart'), ('shell', 'Recovery console')]
    i = 0
    show('\n  Left / Right    Choose        Enter    Select\n')
    with controls():
        while True:
            show('\r  ' + '    '.join(ACTIVE + ' > ' + name + ' ' + RESET
                                    if j == i else '   ' + name + ' '
                                    for j, (_, name) in enumerate(actions)))
            k = key()
            if k in ('left', 'up'):
                i = max(0, i - 1)
            elif k in ('right', 'down'):
                i = min(len(actions) - 1, i + 1)
            elif k == 'esc':
                i = 0
            elif k == 'enter' and i:
                show('\n')
                return actions[i][0]


def adjust(dt, field, delta, first_year):
    parts = [dt.day, dt.month, dt.year, dt.hour, dt.minute]
    limits = [(1, calendar.monthrange(dt.year, dt.month)[1]), (1, 12),
              (first_year, first_year + 20), (0, 23), (0, 59)]
    lo, hi = limits[field]
    n = parts[field] + delta
    parts[field] = max(lo, min(n, hi)) if field == 2 else lo + (n - lo) % (hi - lo + 1)
    day, month, year, hour, minute = parts
    return datetime(year, month, min(day, calendar.monthrange(year, month)[1]), hour, minute)


def clock(zone, built):
    """Only set the live clock after the owner accepts a valid local time."""
    origin = datetime.fromtimestamp(built, zone)
    now = time.time()
    stale = now <= built - 86400 or now > built + 20 * 366 * 86400
    dt = datetime.fromtimestamp(built if stale else now, zone).replace(tzinfo=None, second=0, microsecond=0)
    edited = stale
    field = 4
    message = 'USB build time shown. Set it to the time on your phone.' if stale else 'Check the date and time against your phone.'
    with controls():
        while True:
            if not edited:
                dt = datetime.now(zone).replace(tzinfo=None, second=0, microsecond=0)
            values = [dt.strftime(fmt) for fmt in ('%d', '%b', '%Y', '%H', '%M')]
            fields = '  '.join((ACTIVE if i == field else '') + v.center(7) + RESET
                               for i, v in enumerate(values))
            show(header('1 / 3    Local time    /    ' + zone.key) +
                 '  ' + WARN + message + RESET + '\n\n'
                 '    Day     Month     Year     Hour    Minute\n  ' + fields + '\n\n'
                 '  Left / Right    Select a field     Up / Down    Change value\n'
                 '  Enter           Start checks       Esc          Back\n\n'
                 '  Use 24-hour time. The SSD stays read-only during checks.\n')
            k = key()
            if k == 'esc':
                return False
            if k in ('left', 'right'):
                field = (field + (1 if k == 'right' else -1)) % 5
            if k in ('up', 'down'):
                dt = adjust(dt, field, 1 if k == 'up' else -1, origin.year - 1)
                edited = True
                message = 'Check the date and time against your phone.'
            if k != 'enter':
                continue
            stamp = dt.replace(tzinfo=zone).timestamp() if edited else time.time()
            if stamp <= built - 86400:
                message = 'Date is too early for this USB. Check the day, month and year.'
                continue
            if edited and datetime.fromtimestamp(stamp, zone).replace(tzinfo=None) != dt:
                message = 'This hour is skipped by daylight saving. Choose another hour.'
                continue
            if edited:
                time.clock_settime(time.CLOCK_REALTIME, stamp)
            show(header('Checking your Dell') +
                 '  ' + datetime.now(zone).strftime('%d %b %Y   %H:%M') + '   ' + zone.key +
                 '\n  The SSD is read-only. Keep the charger and USB connected.\n\n')
            return True


if __name__ == '__main__':
    print({'home': lambda: home(sys.argv[2] == 'yes'), 'finish': finish}[sys.argv[1]]())
