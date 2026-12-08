# Каталог, решение и пробник

- [Brilliant, официальный разбор интерактивов со скриншотом математической клавиатуры](https://brilliant.org/help/features/how-do-i-use-interactives-on-brilliant/). Взяли идею поля с экранным вводом рядом с условием. Ввод краткого ответа ОГЭ поддерживает цифры, минус и десятичную запятую. Физическая клавиатура работает через то же поле.
- [Quizlet, официальный экран и материалы Learn](https://quizlet.com/features/learn). Взяли идею коротких сессий с конкретным следующим действием после обратной связи. Экран результата ведёт к повторению задач, потребовавших помощи, и к проверенной подборке.
- [Kokonut UI, Action Search Bar на 21st.dev](https://mcp.21st.dev/%40kokonutd/components/action-search-bar) · [официальный исходник](https://github.com/kokonut-labs/kokonutui/blob/main/components/kokonutui/action-search-bar.tsx) · [MIT](https://github.com/kokonut-labs/kokonutui/blob/main/LICENSE). Из компонента 2.0 взят и сокращён алгоритм ранжирования по совпадению непрерывных фрагментов, начал слов и подпоследовательностей. Адаптация использует результаты по числу и названиям тем и вариантов, клавиатурное управление списком и появление результатов через Motion.
- [React Simple Keyboard](https://github.com/hodgef/react-simple-keyboard) · [MIT](https://github.com/hodgef/react-simple-keyboard/blob/master/LICENSE). Нативные кнопки, три раскладки для чисел, кодов и ответов №11/19, русские имена функциональных клавиш. [Base UI](https://base-ui.com/react/overview/quick-start) предоставляет диалоги, вкладки, варианты ответа, прогресс и аккордеон разбора.
- Задачи, рисунки, происхождение каждой карточки и действующие форматы ответов описаны в [реестре источников банка](../src/sources.md). В пробниках №1–5 образуют один сюжет. Краткие ответы проверяются общей функцией банка. Письменные решения оцениваются учеником по приложенным рубрикам. Полный пробник длится 235 минут и даёт до 31 балла, из которых до 12 относятся к самооценке. Короткие режимы используют тот же таймер.

Скриншоты Brilliant и Quizlet использованы как визуальные референсы. Их графика, код и условия заданий отсутствуют в сборке. Уникальность результата рассчитывается по идентификаторам самостоятельно решённых карточек из истории демопрофиля, включая начальные учебные записи. Результат сопоставляется с предыдущим пробником с тем же набором номеров.

## Уведомление Kokonut UI

MIT License

Copyright (c) 2025 kokonutUI

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
