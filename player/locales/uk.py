STRINGS: dict = {
    # main_window — menus
    '&File':                         '&Файл',
    '&Open...':                      '&Відкрити...',
    'E&xit':                         'В&ихід',
    '&Tools':                        '&Інструменти',
    '&View':                         '&Вигляд',
    'Full Screen (F11)':             'Повний екран (F11)',
    '&Settings...':                  '&Налаштування...',
    '&Playlist':                     '&Список відтворення',
    '&Help':                         '&Довідка',
    '&About Vidmd...':               '&Про програму Vidmd...',

    # main_window — corner buttons / tooltips
    'Frame':                         'Кадр',
    'Save current frame (Ctrl+S)':   'Зберегти поточний кадр (Ctrl+S)',
    'Enable debug log':              'Увімкнути debug-лог',
    'Playlist (Ctrl+L)':             'Список відтворення (Ctrl+L)',
    'Always on top':                 'Поверх усіх вікон',

    # playlist
    'Playlist':                      'Список відтворення',
    'Add files…':                    'Додати файли…',
    'Add folder…':                   'Додати теку…',
    'Remove':                        'Прибрати',
    'Clear':                         'Очистити',
    'Remove selected':               'Прибрати вибране',
    'Remove selected (hold Shift to delete files from disk)':
        'Прибрати вибране (з Shift — видалити файли з диска)',
    'Clear playlist':                'Очистити список',
    'Delete files from disk':        'Видалення файлів з диска',
    'Delete the selected files from disk?':
        'Ви хочете видалити файли з диска?',
    '{} file(s) will be permanently deleted. This cannot be undone.':
        'Буде безповоротно видалено файлів: {}. Цю дію не можна скасувати.',
    'Could not delete some files:\n{}':
        'Не вдалося видалити деякі файли:\n{}',
    'Previous track':                'Попередній ролик',
    'Next track':                    'Наступний ролик',
    'Move up':                       'Перемістити вгору',
    'Move down':                     'Перемістити вниз',
    'Shuffle':                       'Впереміш',
    'Repeat: off':                   'Повтор: вимк',
    'Repeat: all':                   'Повтор: список',
    'Repeat: one':                   'Повтор: один',
    '(missing)':                     '(немає файлу)',
    'Add files to playlist':         'Додати файли до списку',
    'Add folder to playlist':        'Додати теку до списку',

    # playlist — save / load
    'Save Playlist...':                      'Зберегти список...',
    'Open Playlist...':                      'Відкрити список...',
    'Save Playlist':                         'Зберегти список',
    'Open Playlist':                         'Відкрити список',
    'Vidmd playlist (*.vidmd.json *.json)':  'Список Vidmd (*.vidmd.json *.json)',
    'Playlist saved':                        'Список збережено',
    'Could not save playlist: {}':           'Не вдалося зберегти список: {}',
    'Could not open playlist: {}':           'Не вдалося відкрити список: {}',
    'Not a valid Vidmd playlist file':       'Це не файл списку Vidmd',

    # main_window — status bar
    'No file loaded':                'Файл не завантажено',
    'Playback error':                'Помилка відтворення',
    'Logging stopped':               'Лог зупинено',

    # main_window — dynamic status (format strings)
    'Saved: {}':                     'Збережено: {}',
    'Error: {}':                     'Помилка: {}',
    'Logging to: {}':                'Лог: {}',
    'File not recognized as video: {}': 'Файл не розпізнано як відео: {}',

    # main_window — file dialog
    'Open Video File':               'Відкрити відеофайл',
    'Video Files':                   'Відеофайли',
    'All Files':                     'Усі файли',

    # control_bar — labels
    'Frame:':                        'Кадр:',
    'Vol:':                          'Гучн:',
    'Speed:':                        'Швид.',

    # control_bar — tooltips
    'Previous frame (,)':            'Попередній кадр (,)',
    'Play / Pause (Space)':          'Відтворення / Пауза (Пробіл)',
    'Stop':                          'Стоп',
    'Next frame (.)':                'Наступний кадр (.)',
    'Seek backward (←)':             'Перемотка назад (←)',
    'Seek forward (→)':              'Перемотка вперед (→)',
    'Loop playback':                 'Зациклити відтворення',
    'Set/clear marker A  ( [ )':     'Встановити/скинути мітку A  ( [ )',
    'Set/clear marker B  ( ] )':     'Встановити/скинути мітку B  ( ] )',
    'Auto-walk backward':            'Авторух назад по кадрах',
    'Auto-walk forward':             'Авторух вперед по кадрах',
    'Mute':                          'Вимкн. звук',
    'Unmute':                        'Увімкн. звук',

    # theme labels
    'Auto (system)':                 'Авто (як у системі)',
    'Dark':                          'Темна',
    'Light':                         'Світла',

    # frame_saver
    'Save Frame':                    'Зберегти кадр',
    'PNG Image (*.png);;JPEG Image (*.jpg *.jpeg);;WebP Image (*.webp)':
        'PNG-зображення (*.png);;JPEG-зображення (*.jpg *.jpeg);;WebP-зображення (*.webp)',
    'Screenshot was not written':    'Кадр не було записано',

    # settings — dialog / tab titles
    'Settings':                      'Налаштування',
    'Playback':                      'Відтворення',
    'Interface':                     'Інтерфейс',
    'Advanced':                      'Додатково',

    # settings — labels
    'Seek step:':                    'Крок перемотки:',
    'Speeds:':                       'Швидкості:',
    'Frame intervals:':              'Інтервали кадрів:',
    'Language:':                     'Мова:',
    '(restart required)':            '(потрібен перезапуск)',
    'Theme:':                        'Тема:',
    'Thumbnail preview:':            'Попередній перегляд (розмір):',
    'Log file:':                     'Файл логу:',

    # settings — buttons
    'Add':                           'Додати',
    'Edit':                          'Змінити',
    'Delete':                        'Видалити',
    'Reset to defaults':             'За замовчуванням',
    'Browse…':                  'Огляд…',

    # settings — speed dialogs
    'Add speed':                     'Додати швидкість',
    'Speed value (e.g. 0.25, 1.5, 3.0):': 'Значення швидкості (наприклад 0.25, 1.5, 3.0):',
    'Edit speed':                    'Змінити швидкість',
    'New speed value:':              'Нове значення швидкості:',

    # settings — interval dialog
    'Frame interval':                'Інтервал кадрів',
    'Unit:':                         'Одиниця:',
    'Value:':                        'Значення:',
    '→ interval:':              '→ інтервал:',
    'ms between frames':             'мс між кадрами',

    # settings — log file dialog
    'Select log file':               'Вибрати файл логу',
    'Log files (*.log);;All files (*)': 'Файли логу (*.log);;Усі файли (*)',
    '(default: next to main.py)':    '(за замовч. — поруч з main.py)',

    # motion detection
    'Motion detection':              'Детектор руху',
    'Sensitivity:':                  'Чутливість:',
    'Sample every:':                 'Крок вибірки:',
    'Sample unit:':                  'Одиниця кроку:',
    'seconds':                       'секунди',
    'frames':                        'кадри',
    'The first and last frame of every file are always compared. Files with no detected motion are highlighted in the playlist.':
        'Перший і останній кадр кожного файлу завжди порівнюються. Файли без виявленого руху підсвічуються у плейлисті.',
    'Analyze playlist for motion…':  'Перевірити плейлист на рух…',
    'Analyze playlist for motion':   'Перевірка плейлиста на рух',
    'Analyzing playlist for motion…': 'Аналіз плейлиста на рух…',
    'Cancel':                        'Скасувати',
    'The playlist has no analyzable files.': 'У плейлисті немає файлів для аналізу.',
    '(no motion)':                   '(немає руху)',
    'No motion detected':            'Рух не виявлено',
    'Jump to detected motion':       'Перейти до виявленого руху',
    'Motion detector mode':          'Режим детектора руху',
    'Keep zoom when opening the next file': 'Зберігати зум під час відкриття наступного файлу',
    '(motion at {})':                '(рух на {})',
    'Motion detected':               'Рух виявлено',

    # about dialog
    'About Vidmd':                   'Про програму Vidmd',
    'A lightweight video player for Windows.': 'Легкий відеоплеєр для Windows.',
    'License:':                      'Ліцензія:',
    'Copyright':                     'Copyright',
    'GitHub:':                       'GitHub:',
    'Built with:':                   'Створено за допомогою:',
    'Close':                         'Закрити',

    # vmde — protected files
    'Protected file':
        'Захищений файл',
    'Enter the PIN for the protected file\n{}':
        'Введіть PIN для захищеного файлу\n{}',
    'Wrong PIN.':
        'Невірний PIN.',
    'Cannot open protected file {}:\n{}':
        'Не вдалося відкрити захищений файл {}:\n{}',
    'Could not open: {}':
        'Не вдалося відкрити: {}',
    'Protect / unprotect files…':
        'Захист файлів (шифрування)…',
    'Protect files (encrypt)…':
        'Захистити файли (зашифрувати)…',
    'Unprotect files (decrypt)…':
        'Зняти захист (розшифрувати)…',
    'Protect files':
        'Захист файлів',
    'Unprotect files':
        'Зняття захисту',
    'There are no unprotected files to protect.':
        'Немає незахищених файлів для шифрування.',
    'There are no protected files to unprotect.':
        'Немає захищених файлів для розшифрування.',
    'Protecting':
        'Шифрування',
    'Unprotecting':
        'Розшифрування',
    'Protected: {}':
        'Зашифровано: {}',
    'Unprotected: {}':
        'Розшифровано: {}',
    'Skipped: {}':
        'Пропущено: {}',
    'Wrong or missing PIN: {}':
        'Невірний PIN: {}',
    'Cancelled: {}':
        'Скасовано: {}',
    'Failed: {}':
        'Помилок: {}',
    'could not open (wrong PIN)':
        'не вдалося відкрити (невірний PIN)',
    'Choose the PIN for your protected files. The same PIN is used for every file.\n\nRemember it: protected files cannot be recovered without the PIN.':
        "Задайте PIN для захищених файлів. Один PIN використовується для всіх файлів.\n\nЗапам'ятайте його: без PIN захищені файли відновити неможливо.",
    'PIN:':
        'PIN:',
    'Repeat PIN:':
        'Повторіть PIN:',
    'The PIN must not be empty.':
        'PIN не може бути порожнім.',
    'The PINs do not match.':
        'PIN не збігаються.',
    'Enter the PIN of your protected files:':
        'Введіть PIN захищених файлів:',
    'This PIN does not match the PIN of your protected files.':
        'Цей PIN не збігається з PIN ваших захищених файлів.',
    # media info (status bar)
    '{:.2f} Mbps':
        '{:.2f} Мбіт/с',
    '{:.0f} kbps':
        '{:.0f} кбіт/с',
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
        'Відео',
    'Color depth':
        'Глибина кольору',
    'Dynamic range':
        'Динамічний діапазон',
    'Anamorphic':
        'Анаморфне',
    'stored {}×{}, pixel aspect {:.3f}':
        'у файлі {}×{}, пропорції пікселя {:.3f}',
    'Rotation':
        'Поворот',
    'Bitrate':
        'Бітрейт',
    '(file average)':
        '(у середньому по файлу)',
    'Audio':
        'Аудіо',
    'none':
        'немає',
    'Tracks':
        'Доріжки',
    'audio: {}, subtitles: {}':
        'аудіо: {}, субтитри: {}',
    'Duration':
        'Тривалість',
    'File size':
        'Розмір файлу',
    'Dropped frames':
        'Пропущено кадрів',
    '{} (decoder: {})':
        '{} (декодер: {})',
}
