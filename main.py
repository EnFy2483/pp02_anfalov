"""Работа с заказами «Мир фитнеса». РТ 34–45."""
import sys
from connection import connect
import catalog
import psycopg
from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import (QApplication, QDialog, QWidget, QLabel, QPushButton, QLineEdit,
    QDateEdit, QComboBox, QSpinBox, QTableWidgetItem, QTableWidget, QVBoxLayout, QHBoxLayout,
    QFormLayout, QHeaderView, QStackedWidget, QMessageBox, QAbstractItemView)

STATUSES = ("Новый", "В обработке", "Завершён")
LIST_SQL = """
    SELECT o.order_id,o.order_date,concat_ws(' ',u.last_name,u.first_name,u.middle_name),
           coalesce(sum(i.quantity*i.price),0),o.status
    FROM orders o LEFT JOIN users u USING(user_id) LEFT JOIN order_items i USING(order_id)
    GROUP BY o.order_id,u.last_name,u.first_name,u.middle_name
    ORDER BY o.order_date DESC,o.order_id DESC"""
DETAIL_SQL = """
    SELECT i.order_item_id,coalesce(p.name,'Товар удалён'),v.value,i.quantity,i.price,i.quantity*i.price
    FROM order_items i LEFT JOIN products p USING(product_id) LEFT JOIN variants v USING(variant_id)
    WHERE i.order_id=%s ORDER BY i.order_item_id"""

def money(value):
    return f"{value:,.2f} ₽".replace(",", " ").replace(".", ",")

def grid(headers):
    table = QTableWidget(0,len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    return table

def populate(table, rows):
    table.setRowCount(len(rows))
    for row_number, (key, *values) in enumerate(rows):
        for column, value in enumerate(values):
            cell = QTableWidgetItem(str(value))
            cell.setData(Qt.UserRole,key)
            table.setItem(row_number,column,cell)

def selected(table):
    row = table.currentRow()
    return table.item(row,0).data(Qt.UserRole) if row >= 0 else None

def action(layout,text,slot):
    btn=QPushButton(text)
    btn.clicked.connect(slot)
    layout.addWidget(btn)
    return btn

def require_one(cur):
    if cur.rowcount != 1:
        raise ValueError("Запись изменилась. Обновите список.")

def save(parent, operation):
    try:
        with parent.c.transaction():
            operation()
        return True
    except psycopg.errors.ForeignKeyViolation:
        QMessageBox.warning(parent,"Связанные данные","Заказ нельзя удалить: в нём есть позиции.")
    except (ValueError,psycopg.Error) as err:
        QMessageBox.warning(parent,"Изменения не сохранены",str(err))
    return False

class OrderDialog(QDialog):
    def __init__(self,parent,order_id=None):
        super().__init__(parent)
        self.shop=parent
        self.c=parent.c
        self.order_id=order_id
        self.setWindowTitle("Добавить заказ" if order_id is None else f"Редактировать заказ № {order_id}")
        self.resize(690,320)
        self.layout_box=QVBoxLayout(self)
        self.form=QFormLayout()
        self.layout_box.addLayout(self.form)
        self.date=QDateEdit(QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("dd.MM.yyyy")
        self.client=QComboBox()
        for uid,name in self.c.execute("SELECT user_id,concat_ws(' ',last_name,first_name,middle_name) FROM users WHERE role_id=3 ORDER BY 2"):
            self.client.addItem(name,uid)
        self.status=QComboBox()
        self.status.addItems(STATUSES)
        self.status.setCurrentIndex(0)
        self.form.addRow("Дата",self.date)
        self.form.addRow("Клиент",self.client)
        self.form.addRow("Статус",self.status)
        if order_id is not None:
            self.date_btn=action(self.layout_box,"Сохранить дату",self.save_date)
            self.details=grid(["Товар","Вариант","Количество","Цена","Сумма"])
            self.layout_box.addWidget(self.details)
            self.total=QLabel()
            self.layout_box.addWidget(self.total)
            action(self.layout_box,"Удалить выбранную позицию",self.remove_item)
        buttons=QHBoxLayout()
        self.layout_box.addLayout(buttons)
        action(buttons,"Сохранить",self.save_order)
        action(buttons,"Отмена",self.reject)

    def load_order_data(self):
        if self.order_id is None:
            return False
        row=self.c.execute("SELECT order_date,user_id,status FROM orders WHERE order_id=%s",(self.order_id,)).fetchone()
        if row is None:
            QMessageBox.warning(self,"Заказы","Заказ не найден.")
            self.reject()
            return False
        self.date.setDate(QDate(row[0].year,row[0].month,row[0].day))
        self.client.setCurrentIndex(self.client.findData(row[1]))
        self.status.setCurrentText(row[2])
        self.reload_items()
        return True

    def reload_items(self):
        self.shop.fill_details(self.order_id,self.details,self.total)

    def save_order(self):
        uid=self.client.currentData()
        if uid is None:
            QMessageBox.warning(self,"Заказ","Выберите клиента.")
            return
        values=(self.date.date().toPython(),uid,self.status.currentText())
        adding=self.order_id is None
        def persist():
            if adding:
                row=self.c.execute("INSERT INTO orders(order_date,user_id,status) VALUES(%s,%s,%s) RETURNING order_id",values).fetchone()
                self.order_id=row[0]
            else:
                require_one(self.c.execute("UPDATE orders SET order_date=%s,user_id=%s,status=%s WHERE order_id=%s",(*values,self.order_id)))
        if save(self,persist):
            self.accept()

    def save_date(self):
        if save(self,lambda:require_one(self.c.execute("UPDATE orders SET order_date=%s WHERE order_id=%s",(self.date.date().toPython(),self.order_id)))):
            self.shop.load_orders(self.order_id)
            self.shop.notice.setText(f"Дата заказа № {self.order_id} обновлена.")

    def remove_item(self):
        iid=selected(self.details)
        if iid is None:
            QMessageBox.warning(self,"Состав","Выберите позицию.")
            return
        def remove():
            row=self.c.execute("DELETE FROM order_items WHERE order_id=%s AND order_item_id=%s RETURNING product_id,variant_id,quantity",(self.order_id,iid)).fetchone()
            if row is None: raise ValueError("Позиция уже удалена.")
            pid,vid,qty=row
            require_one(self.c.execute("UPDATE stock_items SET quantity=quantity+%s WHERE product_id=%s AND variant_id=%s",(qty,pid,vid)))
        if save(self,remove):
            self.reload_items()
            self.shop.load_orders(self.order_id)
            self.shop.notice.setText(f"Позиция удалена из заказа № {self.order_id}.")

class AddOrderDialog(OrderDialog):
    def __init__(self,parent):
        super().__init__(parent)

class EditOrderDialog(OrderDialog):
    def __init__(self,parent,order_id):
        super().__init__(parent,order_id)

class AddItemDialog(QDialog):
    def __init__(self,parent,order_id):
        super().__init__(parent)
        self.shop=parent
        self.c=parent.c
        self.order_id=order_id
        self.setWindowTitle(f"Добавить товар в заказ № {order_id}")
        self.resize(530,250)
        box=QVBoxLayout(self)
        form=QFormLayout()
        box.addLayout(form)
        self.search=QLineEdit()
        self.search.setPlaceholderText("Поиск по названию товара…")
        self.product=QComboBox()
        self.variant=QComboBox()
        self.qty=QSpinBox()
        self.qty.setRange(1,10)
        self.stock=QLabel()
        for label,widget in [("Найти",self.search),("Товар",self.product),("Размер / вариант",self.variant),("Количество",self.qty),("В наличии",self.stock)]:
            form.addRow(label,widget)
        self.add=action(box,"Добавить в заказ",self.add_item_to_order)
        action(box,"Отмена",self.reject)
        self.search.textChanged.connect(self.load_products)
        self.product.currentIndexChanged.connect(self.load_variants)
        self.variant.currentIndexChanged.connect(self.set_limit)
        self.load_products()

    def load_products(self):
        self.product.clear()
        for pid,name in self.c.execute("SELECT product_id,name FROM products WHERE name ILIKE %s ORDER BY name",('%'+self.search.text().strip()+'%',)):
            self.product.addItem(name,pid)

    def load_variants(self):
        self.variant.clear()
        for vid,name,qty in self.c.execute("SELECT variant_id,value,quantity FROM stock_items JOIN variants USING(variant_id) WHERE product_id=%s ORDER BY variant_id",(self.product.currentData(),)):
            self.variant.addItem(name,(vid,qty))
        self.set_limit()

    def set_limit(self):
        _,qty=self.variant.currentData() or (None,0)
        self.qty.setRange(int(qty>0),qty)
        self.stock.setText(f"{qty} шт.")
        self.add.setEnabled(qty>0)

    def add_item_to_order(self):
        data=self.variant.currentData()
        if not data:return
        pid=self.product.currentData()
        vid=data[0]
        qty=self.qty.value()
        def insert():
            if qty<1:raise ValueError("Выберите количество.")
            row=self.c.execute("UPDATE stock_items SET quantity=quantity-%s WHERE product_id=%s AND variant_id=%s AND quantity>=%s RETURNING price",(qty,pid,vid,qty)).fetchone()
            if row is None: raise ValueError("Недостаточно товара для заказа.")
            price=catalog.display_price(row[0],catalog.recent_sales(self.c,pid))
            self.c.execute("INSERT INTO order_items(order_id,product_id,variant_id,quantity,price) VALUES(%s,%s,%s,%s,%s)",(self.order_id,pid,vid,qty,price))
        if save(self,insert):self.accept()


class StockDialog(QDialog):
    def __init__(self, shop):
        super().__init__(shop)
        self.shop = shop
        self.c = shop.c
        self.setWindowTitle("Админ-панель — остатки на складе")
        self.setMinimumWidth(530)
        box = QVBoxLayout(self)
        form = QFormLayout()
        box.addLayout(form)
        self.item = QComboBox()
        self.current = QLabel()
        self.quantity = QSpinBox()
        self.quantity.setRange(0, 2147483647)
        form.addRow("Товар и вариант", self.item)
        form.addRow("Остаток в базе", self.current)
        form.addRow("Фактически на складе, шт.", self.quantity)
        buttons = QHBoxLayout()
        box.addLayout(buttons)
        self.apply = action(buttons, "Сохранить остаток", self.persist)
        action(buttons, "Закрыть", self.reject)
        self.item.currentIndexChanged.connect(self.show_quantity)
        self.reload()

    def reload(self):
        previous = self.item.currentData()
        rows = self.c.execute("""
            SELECT s.product_id, s.variant_id, p.name, v.value, s.quantity
            FROM stock_items s JOIN products p USING (product_id)
            JOIN variants v USING (variant_id)
            ORDER BY p.name, v.value, s.product_id, s.variant_id
        """).fetchall()
        self.item.clear()
        for pid, vid, name, variant, quantity in rows:
            self.item.addItem(f"{name} — {variant}", (pid, vid, quantity))
            if previous and (pid, vid) == tuple(previous[:2]):
                self.item.setCurrentIndex(self.item.count() - 1)
        self.show_quantity()

    def show_quantity(self):
        item = self.item.currentData()
        self.apply.setEnabled(bool(item))
        self.current.setText(f"{item[2]} шт." if item else "Нет складских позиций")
        self.quantity.setValue(item[2] if item else 0)

    def persist(self):
        item = self.item.currentData()
        if self.shop.role != 1 or not item:
            return
        pid, vid, original = item
        def update():
            cursor = self.c.execute("""
                UPDATE stock_items SET quantity = %s
                WHERE product_id = %s AND variant_id = %s AND quantity = %s
                  AND EXISTS (SELECT 1 FROM users WHERE user_id = %s AND role_id = 1)
            """, (self.quantity.value(), pid, vid, original, self.shop.uid))
            if cursor.rowcount != 1:
                raise ValueError("Остаток или права изменились. Откройте панель заново.")
        if save(self, update):
            self.accept()

class MainWindow(catalog.Catalog):
    def __init__(self,c,uid,role,name):
        super().__init__(c,uid,role,name)
        self.resize(1060,670)
        self.orders_button=QPushButton("Заказы")
        self.layout().itemAt(0).layout().insertWidget(3,self.orders_button)
        self.orders_button.clicked.connect(self.open_orders)
        if self.role == 1:
            admin_panel = QPushButton("Админ-панель")
            self.layout().itemAt(0).layout().insertWidget(4, admin_panel)
            admin_panel.clicked.connect(self.open_admin_panel)
        self.orders_page=QWidget()
        self.stack.addWidget(self.orders_page)
        box=QVBoxLayout(self.orders_page)
        self.role_stack=QStackedWidget()
        for role_name in ("Менеджер","Администратор"):
            page=QWidget()
            row=QHBoxLayout(page)
            row.addWidget(QLabel(f"Управление заказами   ·   {role_name}"))
            self.role_stack.addWidget(page)
        self.role_stack.setMaximumHeight(48)
        box.addWidget(self.role_stack)
        self.orders=grid(["Дата","ФИО клиента","Сумма","Статус"])
        box.addWidget(self.orders,2)
        self.orders.cellClicked.connect(self.on_order_click)
        self.heading=QLabel("Состав заказа")
        box.addWidget(self.heading)
        self.details=grid(["Товар","Вариант","Количество","Цена","Сумма"])
        box.addWidget(self.details,1)
        self.detail_total=QLabel()
        box.addWidget(self.detail_total)
        bar=QHBoxLayout()
        box.addLayout(bar)
        self.new=action(bar,"Добавить заказ",self.open_add_dialog)
        self.item_btn=action(bar,"Добавить позицию",self.open_item_dialog)
        self.edit=action(bar,"Редактировать заказ",self.open_edit_dialog)
        self.delete=action(bar,"Удалить заказ",self.delete_order)
        action(bar,"В каталог",lambda:self.stack.setCurrentIndex(0))
        self.notice=QLabel()
        box.addWidget(self.notice)
        self.setup_role_interface()

    def setup_role_interface(self):
        staff=self.role in (1,2)
        self.role_stack.setCurrentIndex(1 if self.role==1 else 0)
        for button in (self.orders_button,self.new,self.item_btn,self.delete):
            button.setVisible(staff)
        self.edit.setVisible(self.role==1)

    def open_admin_panel(self):
        if self.role != 1:
            return
        try:
            if StockDialog(self).exec() == QDialog.Accepted:
                self.refresh()
        except psycopg.Error as error:
            QMessageBox.warning(self, "Остатки на складе", str(error))

    def open_orders(self):
        if self.role not in (1,2):return
        self.stack.setCurrentWidget(self.orders_page)
        self.setWindowTitle("Мир фитнеса — Заказы")
        self.load_orders()

    def load_orders(self,focus=None):
        rows=self.c.execute(LIST_SQL).fetchall()
        populate(self.orders,[(oid,date.strftime("%d.%m.%Y"),name,money(total),status) for oid,date,name,total,status in rows])
        self.details.setRowCount(0)
        self.heading.setText("Состав заказа")
        self.detail_total.setText("Выберите заказ в списке.")
        for i,row in enumerate(rows):
            if row[0]==focus:
                self.orders.selectRow(i)
                self.on_order_click(i,0)
                break

    def on_order_click(self,row,column):
        cell=self.orders.item(row,0)
        if cell is not None:self.load_order_details(cell.data(Qt.UserRole))

    def load_order_details(self,oid):
        if oid is None:return
        self.heading.setText(f"Состав заказа № {oid}")
        self.fill_details(oid,self.details,self.detail_total)

    def fill_details(self,oid,table,label):
        rows=self.c.execute(DETAIL_SQL,(oid,)).fetchall()
        populate(table,[(iid,name,var,qty,money(price),money(total)) for iid,name,var,qty,price,total in rows])
        self.load_total(oid,label)

    def load_total(self,oid,label):
        total=self.c.execute("SELECT coalesce(sum(quantity*price),0) FROM order_items WHERE order_id=%s",(oid,)).fetchone()[0]
        label.setText("Итого: "+money(total))

    def current_order(self):
        oid=selected(self.orders)
        if oid is None:QMessageBox.warning(self,"Заказы","Выберите заказ.")
        return oid

    def open_add_dialog(self):
        if self.role not in (1,2):return
        dialog=AddOrderDialog(self)
        if dialog.exec()==QDialog.Accepted:
            self.load_orders(dialog.order_id)
            self.notice.setText(f"Заказ № {dialog.order_id} добавлен.")

    def open_edit_dialog(self):
        if self.role!=1:return
        oid=self.current_order()
        if oid is None:return
        dialog=EditOrderDialog(self,oid)
        if dialog.load_order_data() and dialog.exec()==QDialog.Accepted:
            self.load_orders(oid)
            self.notice.setText(f"Заказ № {oid} обновлён.")

    def open_item_dialog(self):
        if self.role not in (1,2):return
        oid=self.current_order()
        if oid is not None and AddItemDialog(self,oid).exec()==QDialog.Accepted:
            self.load_orders(oid)
            self.notice.setText(f"Товар добавлен в заказ № {oid}.")

    def delete_order(self):
        if self.role not in (1,2):return
        oid=self.current_order()
        if oid is None:return
        reply=QMessageBox.question(self,"Удаление заказа",f"Удалить заказ № {oid} и все его позиции?",QMessageBox.Yes|QMessageBox.No,QMessageBox.No)
        if reply!=QMessageBox.Yes:return
        if save(self,lambda:self.remove_order(oid)):
            self.load_orders()
            self.notice.setText(f"Заказ № {oid} удалён.")

    def remove_order(self,oid):
        # Блокируем заголовок, чтобы состав не изменился во время удаления.
        self.c.execute("SELECT order_id FROM orders WHERE order_id=%s FOR UPDATE",(oid,))
        items=self.c.execute("DELETE FROM order_items WHERE order_id=%s RETURNING product_id,variant_id,quantity",(oid,)).fetchall()
        for pid,vid,qty in sorted(items):
            require_one(self.c.execute("UPDATE stock_items SET quantity=quantity+%s WHERE product_id=%s AND variant_id=%s",(qty,pid,vid)))
        require_one(self.c.execute("DELETE FROM orders WHERE order_id=%s",(oid,)))

class Login(catalog.Login):
    def open(self,uid,role,name):
        self.window=MainWindow(self.c,uid,role,name)
        self.window.show()
        self.accept()

def configure(app):
    app.setStyle("Fusion")
    app.setStyleSheet("""
        QWidget {background:#fafcfb; color:#152d27; font-family:Calibri; font-size:11pt;}
        QPushButton {padding:6px 10px; background:#e2f1e9; border:1px solid #9db8a8; border-radius:4px;}
        QPushButton:hover {background:#cee7d9;}
        QPushButton:disabled {color:#738179; background:#eff1ef;}
        QLineEdit,QComboBox,QSpinBox,QDateEdit,QTableWidget {background:white; color:#151a18;}
        QHeaderView::section {background:#dbeae1; padding:5px; border:1px solid #c6d6cb;}
        QTableWidget::item:selected {background:#bddac9; color:#17251c;}
    """)

if __name__=="__main__":
    app=QApplication(sys.argv)
    configure(app)
    try:
        with connect() as connection:
            login=Login(connection)
            login.show()
            sys.exit(app.exec())
    except psycopg.Error as error:
        QMessageBox.critical(None,"PostgreSQL",str(error))
