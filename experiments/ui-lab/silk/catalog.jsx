import { MousePointer2, TextCursorInput, SlidersHorizontal, PanelsTopLeft, Bell, Layers3, LayoutDashboard, Type } from 'lucide-react';
import { copyFor } from '@/app/dev/ui/labels';
import { words, locales } from '../model.mjs';

const labels = {
  baseText:['База','Base','База'], mutedShort:['Серый','Muted','Сірий'],
  readingShort:['Чтение','Reading','Читання'],
  onShort:['Вкл','On','Увімк'], offShort:['Выкл','Off','Вимк'], partial:['Частично','Mixed','Частково'],
  display:['Крупный','Display','Великий'], noResults:['Ничего не найдено','Nothing found','Нічого не знайдено'],
  wide:['Широкий','Wide','Широкий'], danger:['Ошибка','Error','Помилка'],
  unsaved:['Есть несохранённые изменения','Unsaved changes','Є незбережені зміни'],
  library:['Библиотека','Library','Бібліотека'], all:['Все компоненты','All components','Усі компоненти'],
  sections:['Разделы','Sections','Розділи'], favorites:['Избранное','Favorites','Обране'],
  lookUp:['Найти компонент','Find a component','Знайти компонент'],
  intro:['40 компонентов в 8 разделах','40 components in 8 sections','40 компонентів у 8 розділах'],
  noStars:['Отметьте нужные компоненты звёздочкой.','Star components to keep them here.','Позначте потрібні компоненти зірочкою.'],
  compareStates:['Сравнить варианты','Compare variants','Порівняти варіанти'],
  startOver:['Сбросить примеры','Reset examples','Скинути приклади'],
  layers:['Всплывающие элементы','Overlays','Спливні елементи'],
  feedback:['Обратная связь','Feedback','Зворотний зв’язок'],
  structure:['Навигация и макеты','Navigation & layouts','Навігація й макети'],
  buttons:['Кнопки','Buttons','Кнопки'], fields:['Поля ввода','Input fields','Поля введення'],
  choices:['Выбор и настройка','Selection & controls','Вибір і налаштування'],
  data:['Данные','Data','Дані'], typography:['Типографика','Typography','Типографіка'],
  standard:['Обычное','Default','Звичайний'], sm:['Малый','Small','Малий'], md:['Средний','Medium','Середній'],
  lg:['Большой','Large','Великий'], filled:['Заполнено','Filled','Заповнено'],
  blank:['Пусто','Empty','Порожньо'], active:['Включено','On','Увімкнено'], off:['Выключено','Off','Вимкнено'],
  horizontal:['По горизонтали','Horizontal','Горизонтально'], vertical:['По вертикали','Vertical','Вертикально'],
  emptyState:['Нет данных','No data','Немає даних'], several:['Несколько','Multiple','Кілька'],
  editable:['С удалением','Removable','З видаленням'], size2:['Два','Two','Два'], size4:['Четыре','Four','Чотири'],
  portrait:['Портрет','Portrait','Портрет'], initials:['Инициалы','Initials','Ініціали'],
  media:['С обложкой','With cover','З обкладинкою'], plain:['Без обложки','No cover','Без обкладинки'],
  short:['Кратко','Compact','Стисло'], expanded:['Подробно','Detailed','Докладно'],
  row:['Строка','Row','Рядок'], column:['Колонка','Column','Колонка'], flush:['Без отступов','Flush','Без відступів'],
  mutedText:['Второстепенный','Muted','Другорядний'], title:['Заголовок','Title','Заголовок'],
  editorial:['Редакционный','Editorial','Редакційний'], reading:['Для чтения','Reading','Для читання'],
  content:['Контент','Content','Вміст'], full:['Весь экран','Full width','На весь екран'],
  noTag:['Вернуть теги','Restore tags','Повернути теги'],
  note:['Подготовить обложку проекта','Prepare the project cover','Підготувати обкладинку проєкту'],
  hint:['До 40 символов','Up to 40 characters','До 40 символів'],
  destructive:['Опасное действие','Destructive','Небезпечна дія'],
  deleteLabel:['Удалить','Delete','Видалити'],
  unreadOnly:['Только непрочитанные','Unread only','Лише непрочитані'],
  completeLabel:['Завершено','Complete','Завершено'],
};

export function translate(locale) {
  const i=locales.indexOf(locale);
  return {...copyFor(locale), ...Object.fromEntries(Object.entries({...words,...labels}).map(([key,list])=>[key,list[i]]))};
}

export const sections = [
  ['buttons',MousePointer2,['Button','IconButton','ButtonGroup']],
  ['fields',TextCursorInput,['Input','SearchInput','Select','Textarea','FormSections']],
  ['choices',SlidersHorizontal,['Switch','Checkbox','Radio','RadioGroup','SegmentedControl','MultiChoice','Slider','Chip']],
  ['layers',PanelsTopLeft,['Dialog','DropdownMenu','Popover','Tooltip','Toast']],
  ['feedback',Bell,['Badge','Progress','Skeleton','ContentState','Notice']],
  ['data',Layers3,['Avatar','AvatarGroup','ListItem','Card','CardGrid','ListGroup','Table']],
  ['structure',LayoutDashboard,['Tabs','Navigation','Stack','AppShell','Container']],
  ['typography',Type,['Heading','Text']],
];
export const keywords = {
  Button:'кнопка зберегти сохранить', IconButton:'кнопка иконка іконка', ButtonGroup:'группа кнопок група кнопок',
  Input:'поле ввода поле введення', SearchInput:'поиск пошук', Select:'выпадающий список випадаючий список',
  Textarea:'текст заметки нотатки', FormSections:'форма секции секції', Switch:'переключатель перемикач тумблер',
  Checkbox:'чекбокс флажок прапорець', Radio:'радиокнопка радіокнопка', RadioGroup:'радиокнопки радіокнопки',
  SegmentedControl:'сегменты сегменти', MultiChoice:'множественный выбор множинний вибір', Slider:'слайдер ползунок повзунок',
  Chip:'теги метки мітки', Dialog:'модальное окно модальне вікно', DropdownMenu:'меню', Popover:'поповер',
  Tooltip:'подсказка підказка', Toast:'уведомление сповіщення', Badge:'бейдж статус', Progress:'прогресс прогрес',
  Skeleton:'скелетон загрузка завантаження', ContentState:'состояние стан', Notice:'сообщение повідомлення уведомление сповіщення',
  Avatar:'аватар', AvatarGroup:'аватары аватари', ListItem:'список строка рядок', ListGroup:'список группа група',
  Card:'карточка картка', CardGrid:'сетка карточек сітка карток', Table:'таблица таблиця',
  Tabs:'вкладки табы таби', Navigation:'навигация навігація меню', Stack:'стек', AppShell:'каркас макет',
  Container:'контейнер', Heading:'заголовок', Text:'текст',
};
export const names = sections.flatMap(([, ,items])=>items);
const field = ['filled','blank','errorState','disabled'];
const choice = ['active','off','disabled'];
const tones = ['success','info','warning','danger'];
const sizes = ['sm','md','lg'];
export const variants = {
  Button:['standard','loadingState','disabled','sm','lg','ghost','destructive'], IconButton:[...sizes,'disabled'],
  ButtonGroup:['standard','primary','ghost','disabled'], Input:field, SearchInput:field, Select:field,
  Textarea:field, FormSections:['notes','members','blank'], Checkbox:['active','off','mixed','errorState','disabled'],
  Switch:choice, Radio:choice, RadioGroup:['horizontal','vertical','errorState','disabled'],
  SegmentedControl:['standard','size4','disabled'], MultiChoice:['several','blank','errorState','disabled'],
  Slider:['standard','blank','completeLabel','disabled'], Chip:['standard','editable','disabled'],
  Dialog:['modal','panel'], DropdownMenu:['below','above','disabled'], Popover:['below','above','disabled'],
  Tooltip:['above','below'], Toast:tones, Badge:['standard','accent','success','warning','danger','neutral'],
  Progress:['standard','blank','completeLabel'], Skeleton:['portrait','lineShape','blockShape'],
  ContentState:['emptyState','loadingState','errorState'], Notice:tones,
  Avatar:['portrait','initials','sm','lg'], AvatarGroup:['portrait','initials','size2','size4'],
  Card:['media','plain'], CardGrid:['sm','md','lg'], ListItem:['expanded','short'],
  ListGroup:['expanded','short'], Table:['expanded','short'], Tabs:['standard','disabled'],
  AppShell:['standard','flush'], Navigation:['expanded','short'], Stack:['row','column'],
  Container:['reading','content','wide','full'], Heading:['title','display','editorial'], Text:['standard','mutedText','accent','danger','disabled'],
};
