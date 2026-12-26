export const designs = ['Petal', 'Vector', 'Folio', 'Glaze', 'Punch', 'Index', 'Mist', 'Iris', 'Dew', 'Silk'];
export const original = [0,1,2,3,4,5];
export const blends = [6,7,8,9];
export const panels = ['card', 'form', 'controls'];
export const locales = ['ru', 'en', 'uk'];
export const categories = ['branding', 'interface', 'photo', 'motion', 'print', 'illustration'];
export const initial = {
  name: 'Orbit Studio', category: 'branding', notify: true, link: true, favorite: false,
  progress: 68, priority: 1, view: 0, tags: [0, 1], people: [0, 1, 2],
};
export const words = {
  Petal: ['Объём, плавные линии и мягкий свет', 'Soft depth, flowing curves and diffused light', 'Об’єм, плавні лінії та м’яке світло'],
  Vector: ['Срезанные углы и приборная графика', 'Clipped corners and instrument graphics', 'Зрізані кути та приладова графіка'],
  Folio: ['Журнальная типографика и тонкие линии', 'Editorial type and fine rules', 'Журнальна типографіка й тонкі лінії'],
  Glaze: ['Прозрачные слои и преломление света', 'Translucent layers and refracted light', 'Прозорі шари та заломлення світла'],
  Punch: ['Жирный контур и печатные тени', 'Heavy outlines and print shadows', 'Товстий контур і друковані тіні'],
  Index: ['Компактная сетка и монохром', 'Compact grid and monochrome', 'Компактна сітка та монохром'],
  Mist: ['Серо-синий акцент и тонкие границы', 'Slate accents and fine borders', 'Сіро-синій акцент і тонкі межі'],
  Iris: ['Чёткая сетка и мягкий фиолетовый акцент', 'A crisp grid with soft violet accents', 'Чітка сітка й м’який фіолетовий акцент'],
  Dew: ['Матовые поля и мятные акценты', 'Matte fields with mint accents', 'Матові поля та м’ятні акценти'],
  Silk: ['Плавные контуры и тёплый лиловый', 'Soft contours in warm lilac', 'Плавні контури й теплий бузковий'],
  originals: ['Показать Index и Petal', 'Show Index and Petal', 'Показати Index та Petal'],
  concept: ['Концепции', 'Concepts', 'Концепції'], compare: ['Сравнение', 'Compare', 'Порівняння'],
  mix: ['Свой набор', 'My mix', 'Свій набір'], lang: ['Язык', 'Language', 'Мова'],
  light: ['Светлая тема', 'Light theme', 'Світла тема'], dark: ['Тёмная тема', 'Dark theme', 'Темна тема'],
  mixHint: ['Выберите стиль для каждого блока', 'Choose a style for each section', 'Виберіть стиль для кожного блоку'],
  previous: ['Предыдущая концепция', 'Previous concept', 'Попередня концепція'],
  next: ['Следующая концепция', 'Next concept', 'Наступна концепція'],
  reset: ['Сбросить пример', 'Reset demo', 'Скинути приклад'],
  all: ['Все элементы', 'All elements', 'Усі елементи'], entry: ['Поле ввода', 'Text input', 'Поле вводу'],
  dropdown: ['Список', 'Select', 'Список'], checks: ['Переключатели', 'Toggles', 'Перемикачі'],
  actions: ['Кнопки', 'Buttons', 'Кнопки'], segments: ['Сегменты', 'Segments', 'Сегменти'],
  radio: ['Радиокнопки', 'Radio buttons', 'Радіокнопки'], slider: ['Ползунок', 'Slider', 'Повзунок'],
  card: ['Карточка', 'Card', 'Картка'], form: ['Форма', 'Form', 'Форма'],
  controls: ['Управление', 'Controls', 'Керування'],
  settings: ['Настройки', 'Settings', 'Налаштування'], details: ['Детали проекта', 'Project details', 'Деталі проєкту'],
  name: ['Название проекта', 'Project name', 'Назва проєкту'], category: ['Категория', 'Category', 'Категорія'],
  branding: ['Брендинг', 'Branding', 'Брендинг'], interface: ['Интерфейсы', 'Interfaces', 'Інтерфейси'],
  photo: ['Фото', 'Photography', 'Фото'], motion: ['Анимация', 'Animation', 'Анімація'],
  print: ['Полиграфия', 'Print', 'Поліграфія'], illustration: ['Иллюстрация', 'Illustration', 'Ілюстрація'],
  notify: ['Уведомления', 'Notifications', 'Сповіщення'], link: ['Доступ по ссылке', 'Link access', 'Доступ за посиланням'],
  save: ['Сохранить', 'Save', 'Зберегти'], cancel: ['Отмена', 'Cancel', 'Скасувати'],
  saved: ['Настройки сохранены', 'Settings saved', 'Налаштування збережено'],
  invalid: ['Введите название', 'Enter a project name', 'Введіть назву'],
  working: ['В работе', 'In progress', 'У роботі'], done: ['Готово', 'Complete', 'Готово'],
  members: ['Команда', 'Team', 'Команда'], editTeam: ['Изменить команду', 'Edit team', 'Змінити команду'],
  progress: ['Прогресс', 'Progress', 'Прогрес'], files: ['12 файлов', '12 files', '12 файлів'],
  open: ['Открыть проект', 'Open project', 'Відкрити проєкт'], close: ['Закрыть', 'Close', 'Закрити'],
  star: ['В избранном', 'Favorite', 'В обраному'], view: ['Вид', 'View', 'Вигляд'],
  grid: ['Сетка', 'Grid', 'Сітка'], list: ['Список', 'List', 'Список'], table: ['Таблица', 'Table', 'Таблиця'],
  tags: ['Теги', 'Tags', 'Теги'], design: ['Дизайн', 'Design', 'Дизайн'], web: ['Веб', 'Web', 'Веб'], app: ['Приложение', 'App', 'Застосунок'],
  priority: ['Приоритет', 'Priority', 'Пріоритет'], low: ['Низкий', 'Low', 'Низький'],
  medium: ['Средний', 'Medium', 'Середній'], high: ['Высокий', 'High', 'Високий'],
  theme: ['Стиль', 'Style', 'Стиль'], mode: ['Режим', 'Mode', 'Режим'], ready: ['Готово', 'Done', 'Готово'],
  empty: ['Не выбраны', 'None selected', 'Не вибрано'],
  state: ['Состояние', 'State', 'Стан'], normal: ['Обычное', 'Default', 'Звичайний'],
  error: ['Ошибка', 'Error', 'Помилка'], disabled: ['Недоступно', 'Disabled', 'Недоступно'],
};
export function toggle(items, value) {
  return items.includes(value) ? items.filter(i => i !== value) : [...items, value];
}
