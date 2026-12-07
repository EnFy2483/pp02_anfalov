-- РТ 34–45. В pgAdmin откройте Query Tool для pp02_anfalov_m3_20261201.
-- Выполните SET, затем выделяйте нужный SELECT и нажимайте F5.
SET search_path TO m4_anfalov_20261204;

-- РТ 34–35. Ожидаются три зарегистрированные роли. У гостя отдельной строки нет.
SELECT role_id,name FROM roles ORDER BY role_id;

-- РТ 36 и 40. В списке видны также пустые заказы с суммой 0.
SELECT o.order_id,o.order_date,concat_ws(' ',u.last_name,u.first_name,u.middle_name) AS клиент,
       coalesce(sum(i.quantity*i.price),0) AS сумма,o.status
FROM orders o LEFT JOIN users u USING(user_id) LEFT JOIN order_items i USING(order_id)
GROUP BY o.order_id,u.last_name,u.first_name,u.middle_name ORDER BY o.order_date DESC,o.order_id DESC;

-- РТ 37 и 39. Учебный заказ № 18 содержит две гантели по 553,13 ₽, всего 1 106,26 ₽.
SELECT i.order_id,coalesce(p.name,'Товар удалён') AS товар,v.value AS вариант,
       i.quantity,i.price,i.quantity*i.price AS сумма
FROM order_items i LEFT JOIN products p USING(product_id) LEFT JOIN variants v USING(variant_id)
WHERE i.order_id=18 ORDER BY i.order_item_id;
SELECT coalesce(sum(quantity*price),0) AS итог FROM order_items WHERE order_id=18;
-- Поиск по части названия и варианты модели из реального справочника.
SELECT p.product_id,p.name,v.value,s.quantity,s.price FROM products p
JOIN stock_items s USING(product_id) JOIN variants v USING(variant_id)
WHERE p.name ILIKE '%гантель%' ORDER BY p.name,s.variant_id;

-- РТ 38, 40 и 41. Для выбора клиента используются пользователи роли 3.
SELECT user_id,concat_ws(' ',last_name,first_name,middle_name) AS клиент
FROM users WHERE role_id=3 ORDER BY клиент;
SELECT column_name,data_type,column_default FROM information_schema.columns
WHERE table_schema='m4_anfalov_20261204' AND table_name='orders' AND column_name='status';
-- В текущем комплекте поле уже создано; по умолчанию «Новый».
-- Для исходной схемы без поля достаточно одного изменения:
-- ALTER TABLE m4_anfalov_20261204.orders ADD COLUMN IF NOT EXISTS status varchar(50) DEFAULT 'Новый';
SELECT order_id,order_date,user_id,status FROM orders WHERE order_id=18;

-- РТ 42–45. После удаления контрольного заказа № 16 оба счётчика равны нулю.
SELECT (SELECT count(*) FROM orders WHERE order_id=16) AS заказов,
       (SELECT count(*) FROM order_items WHERE order_id=16) AS позиций;
-- После отката удаления товара № 1 эта строка и её связь с заказом сохраняются.
SELECT o.order_id,p.product_id,p.name,i.quantity FROM orders o
JOIN order_items i USING(order_id) JOIN products p USING(product_id) WHERE o.order_id=18;
