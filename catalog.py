"""Учебный каталог «Мир фитнеса» для ПП.02. Запуск: python main.py."""
import os
import shutil
import sys
from pathlib import Path
from uuid import uuid4
from decimal import Decimal, ROUND_HALF_UP

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap, QIcon, QFont
from PySide6.QtWidgets import (QApplication,QDialog,QWidget,QLabel,QLineEdit,QComboBox,
    QSpinBox,QTableWidget,QTableWidgetItem,QPushButton,QMessageBox,QVBoxLayout,
    QHBoxLayout,QStackedWidget,QFileDialog,QHeaderView)
BASE = Path(__file__).resolve().parent
sys.path.append(r'D:\ПП02\Рабочие тетради\Модуль 3\Среда практики')
import psycopg
from psycopg import errors

DB = 'pp02_anfalov_m3_20261201'
def button(layout, text, action):
    widget = QPushButton(text)
    layout.addWidget(widget)
    widget.clicked.connect(action)
    return widget

def display_price(base, orders_count):
    factor = Decimal('0.75') if orders_count == 0 else Decimal(1)
    return (base * factor).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

def recent_sales(c, pid):
    return c.execute("""SELECT count(*) FROM order_items i JOIN orders o USING(order_id)
        WHERE i.product_id=%s AND o.order_date >= date_trunc('month',current_date)-interval '1 month'
        AND o.order_date < date_trunc('month',current_date)""",(pid,)).fetchone()[0]

def checkout(c, uid, cart):
    if not uid or not cart:
        raise ValueError('Для заказа нужны покупатель и позиции')
    with c.transaction():
        oid=c.execute("INSERT INTO orders(order_date,user_id,status) VALUES(current_date,%s,'Новый') RETURNING order_id",(uid,)).fetchone()[0]
        for (pid,vid), (_,qty,_) in sorted(cart.items()):
            row=c.execute("SELECT price,quantity FROM stock_items WHERE product_id=%s AND variant_id=%s FOR UPDATE",(pid,vid)).fetchone()
            if not row or not 0 < qty <= row[1]:
                raise ValueError('Недостаточно товара')
            cur=c.execute("UPDATE stock_items SET quantity=quantity-%s WHERE product_id=%s AND variant_id=%s AND quantity >= %s",(qty,pid,vid,qty))
            if cur.rowcount != 1:
                raise ValueError('Не удалось списать остаток')
            price=display_price(row[0],recent_sales(c,pid))
            c.execute("INSERT INTO order_items(order_id,product_id,variant_id,quantity,price) VALUES(%s,%s,%s,%s,%s)",(oid,pid,vid,qty,price))
    return oid

def table(headers):
    t=QTableWidget(0,len(headers)); t.setHorizontalHeaderLabels(headers)
    t.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    t.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    t.horizontalHeader().setStretchLastSection(True)
    return t

def add_row(t,values):
    i=t.rowCount(); t.insertRow(i)
    for j,value in enumerate(values): t.setItem(i,j,QTableWidgetItem(str(value)))
    return i

class Login(QDialog):
    def __init__(self,c):
        super().__init__();self.c=c;self.setWindowTitle('Мир фитнеса — Вход')
        box=QVBoxLayout(self);box.addWidget(QLabel('Логин:'))
        self.login=QLineEdit();box.addWidget(self.login)
        button(box,'Войти',self.check_login);button(box,'Войти как гость',lambda:self.open(None,None,'Гость'))
        self.resize(360,165)
    def check_login(self):
        login=self.login.text().strip()
        if not login:
            QMessageBox.critical(self,'Ошибка','Введите логин (пробелы не считаются)');return
        if len(login)<3:
            QMessageBox.critical(self,'Ошибка','Логин должен содержать минимум 3 символа');return
        try:
            row=self.c.execute("SELECT user_id,role_id,concat_ws(' ',last_name,first_name,middle_name) FROM users WHERE login=%s",(login,)).fetchone()
        except psycopg.Error:
            QMessageBox.critical(self,'Ошибка','База данных недоступна');return
        if not row:
            QMessageBox.critical(self,'Ошибка','Пользователь не найден');return
        QMessageBox.information(self,'Вход',f'Добро пожаловать, {row[2]}!')
        self.open(*row)
    def open(self,uid,role,name):
        self.window=Catalog(self.c,uid,role,name);self.window.show();self.accept()

class Catalog(QWidget):
    def __init__(self,c,uid,role,name):
        super().__init__();self.c=c;self.uid=uid;self.role=role;self.cart={}
        self.resize(960,590);self.setWindowIcon(QIcon(str(BASE/'resources/icon.ico')))
        box=QVBoxLayout(self);head=QHBoxLayout();box.addLayout(head)
        logo=QLabel();logo.setPixmap(QPixmap(str(BASE/'resources/logo.png')).scaledToWidth(92));head.addWidget(logo)
        head.addWidget(QLabel('Мир фитнеса'));head.addStretch();identity=QLabel(name);identity.setStyleSheet('font-weight:bold');head.addWidget(identity)
        self.basket=button(head,'Корзина',self.show_cart);self.basket.setVisible(uid is not None)
        button(head,'Выход',self.logout)
        self.stack=QStackedWidget();box.addWidget(self.stack)
        self.catalog=QWidget();self.stack.addWidget(self.catalog);page=QVBoxLayout(self.catalog)
        bar=QHBoxLayout();page.addLayout(bar);self.search=QLineEdit();self.search.setPlaceholderText('Название или описание');bar.addWidget(self.search)
        self.cat=QComboBox();self.cat.addItem('Все категории',None)
        for k,v in c.execute('SELECT category_id,name FROM categories ORDER BY name'):self.cat.addItem(v,k)
        bar.addWidget(self.cat);self.sort=QComboBox();self.sort.addItems(['Цена по возрастанию','Цена по убыванию']);bar.addWidget(self.sort)
        self.goods=table(['Фото','Производитель / товар','Категория','В наличии','Цена от, ₽']);page.addWidget(self.goods)
        self.goods.cellDoubleClicked.connect(lambda r,col:self.open_card(r));button(page,'Открыть карточку',lambda:self.open_card(self.goods.currentRow()))
        self.cart_page=QWidget();self.stack.addWidget(self.cart_page);cb=QVBoxLayout(self.cart_page)
        self.lines=table(['ID','Товар / вариант','Штук','Цена, ₽','Сумма, ₽']);self.lines.setColumnHidden(0,True);cb.addWidget(self.lines)
        self.total=QLabel();cb.addWidget(self.total);b=QHBoxLayout();cb.addLayout(b)
        self.amount=QSpinBox();self.amount.setRange(1,9999);b.addWidget(self.amount)
        button(b,'Изменить количество',self.change);button(b,'Удалить позицию',self.remove)
        button(b,'Оформить заказ',self.order);button(b,'Назад',lambda:self.stack.setCurrentIndex(0))
        self.stack.currentChanged.connect(self.title);self.title(0)
        self.search.textChanged.connect(self.refresh);self.cat.currentIndexChanged.connect(self.refresh);self.sort.currentIndexChanged.connect(self.refresh);self.refresh()
    def title(self,i):
        if i==0:self.refresh()
        self.setWindowTitle('Мир фитнеса — '+('Корзина' if i else 'Каталог'))
    def logout(self):
        if QMessageBox.warning(self,'Выход','Выйти из системы?',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:self.close()
    def refresh(self):
        term='%'+self.search.text().strip()+'%';category=self.cat.currentData()
        direction=('ASC','DESC')[self.sort.currentIndex()]
        rows=self.c.execute("""WITH sold AS (SELECT DISTINCT i.product_id FROM order_items i JOIN orders o USING(order_id) WHERE order_date >= date_trunc('month',current_date)-interval '1 month' AND order_date < date_trunc('month',current_date)) SELECT p.product_id,p.name,p.manufacturer,c.name,p.image_path,p.composition,coalesce(sum(s.quantity),0),round(coalesce(min(s.price),p.price)*CASE WHEN sold.product_id IS NULL THEN 0.75 ELSE 1 END,2) AS payable
          FROM products p JOIN categories c USING(category_id) LEFT JOIN stock_items s USING(product_id) LEFT JOIN sold ON sold.product_id=p.product_id
          WHERE (p.name ILIKE %s OR p.description ILIKE %s) AND (%s::int IS NULL OR c.category_id=%s)
          GROUP BY p.product_id,c.name,sold.product_id ORDER BY payable """+direction+", p.product_id",(term,term,category,category)).fetchall()
        self.goods.setRowCount(0);self.ids=[]
        for pid,name,brand,cat,path,composition,qty,price in rows:
            i=add_row(self.goods,['',brand+' / '+name+'\n'+f'{cat} · {qty} шт.'+'\n'+str(composition or ''),cat,qty,price]);self.ids.append(pid)
            self.goods.item(i,0).setIcon(QIcon(str(photo(path))));self.goods.setRowHeight(i,76)
            if qty<=3:
                from PySide6.QtGui import QColor
                for j in range(5):self.goods.item(i,j).setBackground(QColor('#ff8080'))
    def open_card(self,r):
        if r>=0:Card(self,self.ids[r]).exec();self.refresh()
    def show_cart(self):
        if self.uid is None:return
        self.lines.setRowCount(0);total=Decimal(0)
        for key,(name,qty,price) in self.cart.items():
            i=add_row(self.lines,[key[0],name,qty,price,qty*price]);self.lines.item(i,0).setData(Qt.UserRole,key);total+=qty*price
        self.total.setText(f'Итого: {total:.2f} ₽');self.stack.setCurrentIndex(1)
    def key(self):
        r=self.lines.currentRow()
        return tuple(self.lines.item(r,0).data(Qt.UserRole)) if r>=0 else None
    def change(self):
        key=self.key()
        if not key:return
        n=self.amount.value();row=self.c.execute('SELECT quantity FROM stock_items WHERE product_id=%s AND variant_id=%s',key).fetchone()
        if not row or n>row[0]:QMessageBox.warning(self,'Остаток','Недостаточно товара');return
        self.cart[key][1]=n;self.show_cart()
    def remove(self):
        key=self.key()
        if key and QMessageBox.question(self,'Корзина','Удалить выбранную позицию?',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            self.cart.pop(key);self.show_cart()
    def order(self):
        try:oid=checkout(self.c,self.uid,self.cart)
        except (ValueError,psycopg.Error) as e:QMessageBox.critical(self,'Заказ',str(e));return
        self.cart.clear();self.show_cart();self.refresh();self.stack.setCurrentIndex(0)
        QMessageBox.information(self,'Заказ',f'Заказ № {oid} сохранён')

def photo(path):
    if path:
        for folder in (BASE/'resources/Images',BASE/'resources'):
            candidate=folder/Path(path).name
            if candidate.is_file():return candidate
    return BASE/'resources/picture.png'

class Card(QDialog):
    def __init__(self,parent,pid):
        super().__init__(parent);self.shop=parent;self.c=parent.c;self.pid=pid
        self.setWindowTitle('Мир фитнеса — Карточка товара');self.resize(660,320)
        row=self.c.execute("""SELECT p.name,p.manufacturer,c.name,p.description,p.composition,p.image_path
         FROM products p JOIN categories c USING(category_id) WHERE product_id=%s""",(pid,)).fetchone()
        self.name=row[0];layout=QHBoxLayout(self);self.image=QLabel();layout.addWidget(self.image);self.show_image(row[5])
        main=QVBoxLayout();layout.addLayout(main)
        for text in [row[1]+' / '+row[0],row[2],row[3],row[4]]:
            label=QLabel(text or '');label.setWordWrap(True);main.addWidget(label)
        self.variant=QComboBox();main.addWidget(self.variant)
        sales=recent_sales(self.c,pid)
        for vid,v,qty,price in self.c.execute("SELECT variant_id,value,quantity,price FROM stock_items JOIN variants USING(variant_id) WHERE product_id=%s ORDER BY variant_id",(pid,)):
            self.variant.addItem(v,(vid,qty,display_price(price,sales)))
        self.price=QLabel();main.addWidget(self.price);self.spin=QSpinBox();main.addWidget(self.spin)
        self.add=button(main,'Добавить в корзину',self.add_item);self.add.setVisible(parent.uid is not None)
        self.variant.currentIndexChanged.connect(self.update_variant);self.update_variant()
        if parent.role==1:
            button(main,'Загрузить изображение',self.choose);button(main,'Удалить товар',self.delete)
    def show_image(self,path):
        self.image.setPixmap(QPixmap(str(photo(path))).scaled(160,160,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    def update_variant(self):
        _,qty,price=self.variant.currentData() or (None,0,0)
        self.spin.setRange(int(qty>0),qty);self.add.setEnabled(qty>0);self.price.setText(f'Цена: {price} ₽   В наличии: {qty}')
    def add_item(self):
        vid,stock,price=self.variant.currentData();key=(self.pid,vid)
        old=self.shop.cart.get(key,[self.name+' / '+self.variant.currentText(),0,price])
        if old[1]+self.spin.value()>stock:QMessageBox.warning(self,'Остаток','Недостаточно товара');return
        old[1]+=self.spin.value();self.shop.cart[key]=old;self.accept()
    def choose(self):
        src,_=QFileDialog.getOpenFileName(self,'Изображение товара','','Изображения (*.jpg *.jpeg *.png *.webp)')
        if src:self.replace_image(Path(src))
    def replace_image(self,src):
        if QPixmap(str(src)).isNull():QMessageBox.warning(self,'Изображение','Файл не является изображением');return
        dest=BASE/'resources/Images'/(uuid4().hex+src.suffix.lower())
        try:
            shutil.copy2(src,dest)
            with self.c.transaction():
                if self.c.execute('UPDATE products SET image_path=%s WHERE product_id=%s',(dest.name,self.pid)).rowcount!=1:raise ValueError('Товар отсутствует')
        except (OSError,ValueError,psycopg.Error):
            dest.unlink(missing_ok=True);QMessageBox.warning(self,'Изображение','Замена не сохранена');return
        self.show_image(dest.name)
    def delete(self):
        if QMessageBox.question(self,'Удаление','Удалить выбранный товар?',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        try:
            with self.c.transaction():
                self.c.execute('DELETE FROM stock_items WHERE product_id=%s',(self.pid,))
                self.c.execute('DELETE FROM products WHERE product_id=%s',(self.pid,))
        except errors.ForeignKeyViolation:QMessageBox.warning(self,'Удаление','Товар используется в заказах');return
        QMessageBox.information(self,'Удаление','Товар удалён');self.accept()

