-- РТ 38–45. Выберите pp02_anfalov_m3_20261201 и выполните файл ЦЕЛИКОМ (F5).
-- UPDATE и DELETE ниже относятся только к заказу, созданному в этом прогоне.
-- ROLLBACK в конце возвращает данные. Последовательность номеров может пропустить номер.
BEGIN;
SET LOCAL search_path TO m4_anfalov_20261204;
CREATE TEMP TABLE m4_demo (oid integer, pid integer, vid integer) ON COMMIT DROP;
WITH создан AS (
 INSERT INTO orders(order_date,user_id,status)
 SELECT current_date,min(user_id),'Новый' FROM users WHERE role_id=3 RETURNING order_id
)
INSERT INTO m4_demo SELECT order_id,s.product_id,s.variant_id
FROM создан CROSS JOIN LATERAL
 (SELECT product_id,variant_id FROM stock_items WHERE quantity>=2 ORDER BY product_id,variant_id LIMIT 1) s;
-- Две единицы выбранного варианта; цена с правилами индивидуального проекта.
WITH списано AS (
 UPDATE stock_items s SET quantity=s.quantity-2 FROM m4_demo d
 WHERE (s.product_id,s.variant_id)=(d.pid,d.vid) AND s.quantity>=2
 RETURNING s.product_id,s.variant_id,s.price
)
INSERT INTO order_items(order_id,product_id,variant_id,quantity,price)
SELECT d.oid,s.product_id,s.variant_id,2,round(s.price*CASE WHEN EXISTS
 (SELECT 1 FROM order_items i JOIN orders o USING(order_id) WHERE i.product_id=d.pid
 AND o.order_date>=date_trunc('month',current_date)-interval '1 month'
 AND o.order_date<date_trunc('month',current_date)) THEN 1 ELSE 0.75 END,2)
FROM списано s JOIN m4_demo d ON (s.product_id,s.variant_id)=(d.pid,d.vid);
-- Изменение даты, клиента и статуса именно этого заказа.
UPDATE orders SET order_date=current_date+1,status='В обработке',
 user_id=(SELECT max(user_id) FROM users WHERE role_id=3)
WHERE order_id=(SELECT oid FROM m4_demo);
-- Ошибка внешнего ключа обрабатывается во вложенном блоке. Заказ и строка состава сохраняются.
DO $$ BEGIN
 BEGIN
   DELETE FROM orders WHERE order_id=(SELECT oid FROM m4_demo);
   RAISE EXCEPTION 'Не удалось воспроизвести ограничение';
 EXCEPTION WHEN foreign_key_violation THEN
   RAISE NOTICE 'Удаление отклонено: у заказа есть позиции';
 END;
END $$;
SELECT o.order_id,o.order_date,o.status,sum(i.quantity*i.price) AS итог FROM orders o
JOIN order_items i USING(order_id) JOIN m4_demo d ON d.oid=o.order_id GROUP BY o.order_id;
-- Удаляем состав, возвращаем зарезервированное количество и удаляем заголовок.
WITH снято AS (
 DELETE FROM order_items WHERE order_id=(SELECT oid FROM m4_demo) RETURNING product_id,variant_id,quantity
)
UPDATE stock_items s SET quantity=s.quantity+i.quantity FROM снято i
WHERE (s.product_id,s.variant_id)=(i.product_id,i.variant_id);
DELETE FROM orders WHERE order_id=(SELECT oid FROM m4_demo);
SELECT NOT EXISTS(SELECT 1 FROM orders WHERE order_id=(SELECT oid FROM m4_demo)) AS заказ_удалён;
ROLLBACK;
