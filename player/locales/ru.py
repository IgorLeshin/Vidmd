STRINGS: dict = {
    # main_window — menus
    '&File':                         '&Файл',
    '&Open...':                      '&Открыть...',
    'E&xit':                         'В&ыход',
    '&Tools':                        '&Инструменты',
    '&View':                         '&Вид',
    'Full Screen (F11)':             'Полный экран (F11)',
    '&Settings...':                  '&Настройки...',
    '&Playlist':                     '&Плейлист',
    '&Help':                         '&Справка',
    '&About Vidmd...':               '&О программе Vidmd...',

    # main_window — corner buttons / tooltips
    'Frame':                         'Кадр',
    'Save current frame (Ctrl+S)':   'Сохранить текущий кадр (Ctrl+S)',
    'Enable debug log':              'Включить debug-лог',
    'Playlist (Ctrl+L)':             'Плейлист (Ctrl+L)',
    'Always on top':                 'Поверх всех окон',

    # playlist
    'Playlist':                      'Плейлист',
    'Add files…':                    'Добавить файлы…',
    'Add folder…':                   'Добавить папку…',
    'Remove':                        'Убрать',
    'Clear':                         'Очистить',
    'Remove selected':               'Убрать выбранное',
    'Remove selected (hold Shift to delete files from disk)':
        'Убрать выбранное (с Shift — удалить файлы с диска)',
    'Clear playlist':                'Очистить плейлист',
    'Delete files from disk':        'Удаление файлов с диска',
    'Delete the selected files from disk?':
        'Хотите ли вы удалить файлы с диска?',
    '{} file(s) will be permanently deleted. This cannot be undone.':
        'Будет безвозвратно удалено файлов: {}. Это действие нельзя отменить.',
    'Could not delete some files:\n{}':
        'Не удалось удалить некоторые файлы:\n{}',
    'Previous track':                'Предыдущий ролик',
    'Next track':                    'Следующий ролик',
    'Move up':                       'Переместить вверх',
    'Move down':                     'Переместить вниз',
    'Shuffle':                       'Вперемешку',
    'Repeat: off':                   'Повтор: выкл',
    'Repeat: all':                   'Повтор: список',
    'Repeat: one':                   'Повтор: один',
    '(missing)':                     '(нет файла)',
    'Add files to playlist':         'Добавить файлы в плейлист',
    'Add folder to playlist':        'Добавить папку в плейлист',

    # playlist — save / load
    'Save Playlist...':                      'Сохранить плейлист...',
    'Open Playlist...':                      'Открыть плейлист...',
    'Save Playlist':                         'Сохранить плейлист',
    'Open Playlist':                         'Открыть плейлист',
    'Vidmd playlist (*.vidmd.json *.json)':  'Плейлист Vidmd (*.vidmd.json *.json)',
    'Playlist saved':                        'Плейлист сохранён',
    'Could not save playlist: {}':           'Не удалось сохранить плейлист: {}',
    'Could not open playlist: {}':           'Не удалось открыть плейлист: {}',
    'Not a valid Vidmd playlist file':       'Это не файл плейлиста Vidmd',

    # main_window — status bar
    'No file loaded':                'Файл не загружен',
    'Playback error':                'Ошибка воспроизведения',
    'Logging stopped':               'Лог остановлен',

    # main_window — dynamic status (format strings)
    'Saved: {}':                     'Сохранено: {}',
    'Error: {}':                     'Ошибка: {}',
    'Logging to: {}':                'Лог: {}',
    'File not recognized as video: {}': 'Файл не распознан как видео: {}',

    # main_window — file dialog
    'Open Video File':               'Открыть видеофайл',
    'Video Files':                   'Видеофайлы',
    'All Files':                     'Все файлы',

    # control_bar — labels
    'Frame:':                        'Кадр:',
    'Vol:':                          'Гром:',
    'Speed:':                        'Скор.',

    # control_bar — tooltips
    'Previous frame (,)':            'Предыдущий кадр (,)',
    'Play / Pause (Space)':          'Воспроизведение / Пауза (Пробел)',
    'Stop':                          'Стоп',
    'Next frame (.)':                'Следующий кадр (.)',
    'Seek backward (←)':             'Перемотка назад (←)',
    'Seek forward (→)':              'Перемотка вперёд (→)',
    'Loop playback':                 'Зациклить воспроизведение',
    'Set/clear marker A  ( [ )':     'Установить/сбросить метку A  ( [ )',
    'Set/clear marker B  ( ] )':     'Установить/сбросить метку B  ( ] )',
    'Auto-walk backward':            'Автоход назад по кадрам',
    'Auto-walk forward':             'Автоход вперёд по кадрам',
    'Mute':                          'Выкл. звук',
    'Unmute':                        'Вкл. звук',

    # theme labels
    'Auto (system)':                 'Авто (как в системе)',
    'Dark':                          'Тёмная',
    'Light':                         'Светлая',

    # frame_saver
    'Save Frame':                    'Сохранить кадр',
    'PNG Image (*.png);;JPEG Image (*.jpg *.jpeg);;WebP Image (*.webp)':
        'PNG-изображение (*.png);;JPEG-изображение (*.jpg *.jpeg);;WebP-изображение (*.webp)',
    'Screenshot was not written':    'Кадр не был записан',

    # settings — dialog / tab titles
    'Settings':                      'Настройки',
    'Playback':                      'Воспроизведение',
    'Interface':                     'Интерфейс',
    'Advanced':                      'Дополнительно',

    # settings — labels
    'Seek step:':                    'Шаг перемотки:',
    'Speeds:':                       'Скорости:',
    'Frame intervals:':              'Интервалы кадров:',
    'Language:':                     'Язык:',
    '(restart required)':            '(требуется перезапуск)',
    'Theme:':                        'Тема:',
    'Thumbnail preview:':            'Превью (размер):',
    'Log file:':                     'Файл лога:',

    # settings — buttons
    'Add':                           'Добавить',
    'Edit':                          'Изменить',
    'Delete':                        'Удалить',
    'Reset to defaults':             'По умолчанию',
    'Browse…':                  'Обзор…',

    # settings — speed dialogs
    'Add speed':                     'Добавить скорость',
    'Speed value (e.g. 0.25, 1.5, 3.0):': 'Значение скорости (например 0.25, 1.5, 3.0):',
    'Edit speed':                    'Изменить скорость',
    'New speed value:':              'Новое значение скорости:',

    # settings — interval dialog
    'Frame interval':                'Интервал кадров',
    'Unit:':                         'Единица:',
    'Value:':                        'Значение:',
    '→ interval:':              '→ интервал:',
    'ms between frames':             'ms между кадрами',

    # settings — log file dialog
    'Select log file':               'Выбрать файл лога',
    'Log files (*.log);;All files (*)': 'Лог-файлы (*.log);;Все файлы (*)',
    '(default: next to main.py)':    '(по умолчанию — рядом с main.py)',

    # motion detection
    'Motion detection':              'Детектор движения',
    'Sensitivity:':                  'Чувствительность:',
    'Sample every:':                 'Шаг выборки:',
    'Sample unit:':                  'Единица шага:',
    'seconds':                       'секунды',
    'frames':                        'кадры',
    'The first and last frame of every file are always compared. Files with no detected motion are highlighted in the playlist.':
        'Первый и последний кадр каждого файла всегда сравниваются. Файлы без обнаруженного движения выделяются в плейлисте.',
    'Analyze playlist for motion…':  'Проверить плейлист на движение…',
    'Analyze playlist for motion':   'Проверка плейлиста на движение',
    'Analyzing playlist for motion…': 'Анализ плейлиста на движение…',
    'Cancel':                        'Отмена',
    'The playlist has no analyzable files.': 'В плейлисте нет файлов для анализа.',
    '(no motion)':                   '(нет движения)',
    'No motion detected':            'Движение не обнаружено',
    'Jump to detected motion':       'Перейти к обнаруженному движению',
    'Motion detector mode':          'Режим детектора движения',
    'Keep zoom when opening the next file': 'Сохранять зум при открытии следующего файла',
    '(motion at {})':                '(движение на {})',
    'Motion detected':               'Движение обнаружено',

    # about dialog
    'About Vidmd':                   'О программе Vidmd',
    'A lightweight video player for Windows.': 'Лёгкий видеоплеер для Windows.',
    'License:':                      'Лицензия:',
    'Copyright':                     'Copyright',
    'GitHub:':                       'GitHub:',
    'Built with:':                   'Создан с помощью:',
    'Close':                         'Закрыть',

    # vmde — protected files
    'Protected file':
        'Защищённый файл',
    'Enter the PIN for the protected file\n{}':
        'Введите PIN для защищённого файла\n{}',
    'Wrong PIN.':
        'Неверный PIN.',
    'Cannot open protected file {}:\n{}':
        'Не удалось открыть защищённый файл {}:\n{}',
    'Could not open: {}':
        'Не удалось открыть: {}',
    'Protect / unprotect files…':
        'Защита файлов (шифрование)…',
    'Protect files (encrypt)…':
        'Защитить файлы (зашифровать)…',
    'Unprotect files (decrypt)…':
        'Снять защиту (расшифровать)…',
    'Protect files':
        'Защита файлов',
    'Unprotect files':
        'Снятие защиты',
    'There are no unprotected files to protect.':
        'Нет незащищённых файлов для шифрования.',
    'There are no protected files to unprotect.':
        'Нет защищённых файлов для расшифровки.',
    'Protecting':
        'Шифрование',
    'Unprotecting':
        'Расшифровка',
    'Protected: {}':
        'Зашифровано: {}',
    'Unprotected: {}':
        'Расшифровано: {}',
    'Skipped: {}':
        'Пропущено: {}',
    'Wrong or missing PIN: {}':
        'Неверный PIN: {}',
    'Cancelled: {}':
        'Отменено: {}',
    'Failed: {}':
        'Ошибок: {}',
    'could not open (wrong PIN)':
        'не удалось открыть (неверный PIN)',
    'Choose the PIN for your protected files. The same PIN is used for every file.\n\nRemember it: protected files cannot be recovered without the PIN.':
        'Задайте PIN для защищённых файлов. Один PIN используется для всех файлов.\n\nЗапомните его: без PIN защищённые файлы восстановить невозможно.',
    'PIN:':
        'PIN:',
    'Repeat PIN:':
        'Повторите PIN:',
    'The PIN must not be empty.':
        'PIN не может быть пустым.',
    'The PINs do not match.':
        'PIN не совпадают.',
    'Enter the PIN of your protected files:':
        'Введите PIN защищённых файлов:',
    'This PIN does not match the PIN of your protected files.':
        'Этот PIN не совпадает с PIN ваших защищённых файлов.',
    # media info (status bar)
    '{:.2f} Mbps':
        '{:.2f} Мбит/с',
    '{:.0f} kbps':
        '{:.0f} кбит/с',
    '{:.2f} GB':
        '{:.2f} ГБ',
    '{:.1f} MB':
        '{:.1f} МБ',
    '{:.0f} KB':
        '{:.0f} КБ',
    '{:g} kHz':
        '{:g} кГц',
    'Container':
        'Контейнер',
    'Video':
        'Видео',
    'Color depth':
        'Глубина цвета',
    'Dynamic range':
        'Динамический диапазон',
    'Anamorphic':
        'Анаморфное',
    'stored {}×{}, pixel aspect {:.3f}':
        'в файле {}×{}, пропорции пикселя {:.3f}',
    'Rotation':
        'Поворот',
    'Bitrate':
        'Битрейт',
    '(file average)':
        '(в среднем по файлу)',
    'Audio':
        'Аудио',
    'none':
        'нет',
    'Tracks':
        'Дорожки',
    'audio: {}, subtitles: {}':
        'аудио: {}, субтитры: {}',
    'Duration':
        'Длительность',
    'File size':
        'Размер файла',
    'Dropped frames':
        'Пропущено кадров',
    '{} (decoder: {})':
        '{} (декодер: {})',
}
