# TableFlow — план разработки

1. **Готово.** Alembic: версионирование схемы и переход с существующей базы.
2. **Готово.** Статусы: arrived_at, departed_at, No-show, отмена ошибочных отметок, фильтры и история изменений.
3. **Готово.** Рестораны, личные аккаунты, роли Owner / Manager / Staff, изоляция данных и общий планшет.
4. **Готово.** Настройки ресторана: часовой пояс, часы работы, длительность брони и ограничения размера компании. Контакты гостей, заметки и источник.
5. **Готово.** Отдельный редактор зала: создание, перемещение, изменение и удаление столов с учётом существующих броней.
6. **Готово.** Работа на нескольких устройствах.
   - [x] 6.1. Фоновое обновление списка и карты, повторные попытки после потери связи.
   - [x] 6.2. Защита от перезаписи чужих изменений при одновременном редактировании.
   - [x] 6.3. WebSocket для мгновенного обновления броней и карты в пределах ресторана. Сигнал changed после commit, один процесс API.
   - [x] 6.4. Переподключение, heartbeat и резервный polling. Проверены два локальных клиента с обрывом связи.
7. Защищённый пилот: проверка синхронизации на физических ПК и iPad, HTTPS, резервные копии, проверка восстановления, журнал ошибок и базовая защита.
8. Календарь с двумя представлениями: дни × время и столы × время.
9. Онлайн-бронирование: расчёт доступности, страница ресторана, виджет и API для собственных форм. Для гостевой брони требуется телефон или email.
10. Переписка с гостями: шаблоны, отправка из брони, получение ответов из почты и история переписки. Внутренние заметки остаются в рабочей карточке брони.
11. Внешние источники: ссылки Google, проверка доступа к Reserve with Google, API и webhooks с защитой от дублей.
12. Вкладка отчётности: гости, брони, отмены, неявки, загрузка и источники. Состав отчётов согласуем отдельно.
13. Веб-релиз и PWA: удобство, доступность, производительность и установка. Затем отдельная мобильная сборка.

Прогнозирование спроса — после накопления достаточных данных.
Каждый этап заканчиваем рабочим сценарием, проверкой и учебным разбором.

## Security checkpoints

- Step 3: require a session for restaurant data and check restaurant and role on the server. Connect the browser login using an HttpOnly cookie and protect requests that change data from CSRF.
- Step 3: enforce a change of temporary passwords and revoke old sessions after a password change.
- Before the network pilot (step 7): enable HTTPS and Secure cookies, rate-limit login attempts, and keep passwords and tokens out of logs.

### Progress through 2026-12-14

- Step 1 complete: Alembic baseline applied and subsequent revisions verified.
- Step 2 complete: visit timestamps, status filters and history, including undo for arrival, departure, and no-show.
- Step 3 backend checkpoint complete: restaurants, single-restaurant staff accounts, owner provisioning, server sessions and restaurant-scoped API access. Browser login and logout with an HttpOnly cookie and trusted-origin checks are complete.
- Step 3 account checkpoint complete: the profile requires a password change before opening restaurant data. Password changes revoke every active session and require signing in again.
- Step 3 staff creation complete: owners can create managers and staff, and managers can create staff within their own restaurant. New employees must replace their temporary password.
- Step 3 complete: documented a dedicated Staff account for the shared tablet and verified independent browser sessions and role restrictions. Physical iPad validation is part of step 7.
- Step 4 time zone complete: restaurant-local dates, reservation entry and display use the saved IANA time zone. Operator onboarding now derives it from a confirmed street address. Address is read-only in the profile. A live provider check requires a Geoapify key.
- Pilot onboarding: the operator confirms the address and provisions the restaurant and owner. The owner sets their password via a one-time link. Open self-registration can follow the pilot. Staff accounts still use temporary passwords.
- Step 4 opening hours complete: owners and managers can save restaurant-local weekly hours, including closed days and overnight periods. Apply these hours to guest availability in step 9.
- Step 4 booking times complete: weekly last online seating and one standard duration per restaurant. Manual bookings and time changes must fit within configured hours. Guest slot calculation is part of step 9.
- Step 4 party size setting complete: owners and managers can save or clear a restaurant-wide maximum online party size independently of opening hours. Guest booking will apply this limit in step 9.
- Step 4 complete: manual reservations support optional guest email and phone, internal notes and booking source. Guest contact requirements and email conversation are scheduled for steps 9 and 10.
- Step 5 complete: owners and managers can create, move, edit and delete tables in a separate floor editor. Table retirement preserves reservation history. Active and upcoming reservations can be moved manually to suitable free tables before retirement. The editor recommends a free table with the fewest spare seats and lists every suitable destination.

Staff should be able to adjust table capacity for the current shift before online booking is added. Permanent floor plan and capacity changes belong in the manager and owner editor.

Record each completed step here and commit and push its verified changes to the agreed repository.