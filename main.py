import secrets
from functools import wraps
import os

from dotenv import load_dotenv
from flask import (Flask, abort, redirect, render_template, request,
                   session, url_for)
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import check_password_hash, generate_password_hash

from validation import (has_meaningful_text, looks_like_part_number,
                        parse_attributes, parse_price)
import repository
from cart import build_cart

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY")
if not app.secret_key:
    raise RuntimeError("Липсва SECRET_KEY в .env")

app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
csrf = CSRFProtect(app)

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped

def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user_id = session.get("user_id")
        if not user_id:
            return redirect(url_for("login"))
        if not repository.is_admin(user_id):
            abort(404)
        return view(*args, **kwargs)
    return wrapped

STATUS_LABELS = {
    "new": "Нова",
    "in_progress": "В обработка",
    "shipped": "Изпратена",
    "done": "Завършена",
    "cancelled": "Отказана",
    "found": "Намерена",
    "rejected": "Отхвърлена",
}

ORDER_STATUSES = ["new", "in_progress", "shipped", "done", "cancelled"]
REQUEST_STATUSES = ["new", "in_progress", "found", "rejected"]


@app.template_filter("status_bg")
def status_bg(value):
    return STATUS_LABELS.get(value, value)

def parse_part_request(form):
    """Чете и проверява данните за заявка за част. Връща (данни, грешки)."""
    errors = []
    make = form.get("car_make", "").strip()
    model = form.get("car_model", "").strip()
    year = form.get("car_year", type=int)
    vin = form.get("vin", "").strip().upper() or None
    part_number = form.get("part_number", "").strip().upper()
    description = form.get("part_description", "").strip()

    if not make or len(make) > 50 or not has_meaningful_text(make, min_letters=2):
        errors.append("Въведи марка на автомобила (до 50 символа).")
    if not model or len(model) > 50:
        errors.append("Въведи модел на автомобила (до 50 символа).")
    if year is not None and not 1950 <= year <= 2100:
        errors.append("Годината на автомобила не е валидна.")
    if vin and not (len(vin) == 17 and vin.isalnum()):
        errors.append("VIN номерът е с 17 букви и цифри.")

    if part_number and (len(part_number) > 50 or not looks_like_part_number(part_number)):
        errors.append("Номерът на частта не изглежда валиден (например 1K0615301AA или 04465-02220).")

    if description:
        if len(description) > 2000:
            errors.append("Описанието е твърде дълго (до 2000 символа).")
        elif not has_meaningful_text(description):
            errors.append(
                "Опиши частта с думи, например „предни накладки“. "
                "Ако знаеш каталожния номер, въведи го в полето „Номер на частта“."
            )
    elif not part_number:
        errors.append("Опиши частта или въведи нейния номер.")

    data = {
        "make": make, "model": model, "year": year, "vin": vin,
        "part_number": part_number or None,
        "description": description or None,
    }
    return data, errors

@app.context_processor
def inject_globals():
    user_id = session.get("user_id")
    return {
        "cart_count": sum(session.get("cart", {}).values()),
        "is_admin": bool(user_id) and repository.is_admin(user_id),
    }


@app.route("/")
def home():
    category_id = request.args.get("category", type=int)
    return render_template(
        "catalog.html",
        categories=repository.get_categories(),
        products=repository.get_products(category_id),
        selected=category_id,
    )


@app.route("/product/<int:product_id>")
def product_page(product_id):
    product = repository.get_product(product_id)
    if product is None:
        abort(404)
    return render_template("product.html", product=product)


@app.get("/cart")
def cart_page():
    cart = session.get("cart", {})
    products = repository.get_products_by_ids(int(k) for k in cart)
    items, total = build_cart(cart, products)
    return render_template("cart.html", items=items, total=total)


@app.post("/cart/add/<int:product_id>")
def cart_add(product_id):
    product = repository.get_products_by_ids([product_id]).get(product_id)
    if product is None:
        abort(404)

    cart = session.get("cart", {})
    key = str(product_id)
    quantity = min(cart.get(key, 0) + 1, product["stock"])
    if quantity > 0:
        cart[key] = quantity
    session["cart"] = cart
    return redirect(url_for("cart_page"))


@app.post("/cart/update/<int:product_id>")
def cart_update(product_id):
    quantity = request.form.get("quantity", type=int)
    cart = session.get("cart", {})
    key = str(product_id)

    if key in cart:
        product = repository.get_products_by_ids([product_id]).get(product_id)
        if quantity is None or quantity <= 0 or product is None:
            del cart[key]
        else:
            cart[key] = min(quantity, product["stock"])
    session["cart"] = cart
    return redirect(url_for("cart_page"))


@app.post("/cart/remove/<int:product_id>")
def cart_remove(product_id):
    cart = session.get("cart", {})
    cart.pop(str(product_id), None)
    session["cart"] = cart
    return redirect(url_for("cart_page"))

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip() or None
        password = request.form.get("password", "")

        errors = []
        if not name or len(name) > 100:
            errors.append("Въведи име (до 100 символа).")
        if "@" not in email or len(email) > 255:
            errors.append("Въведи валиден имейл.")
        if phone and len(phone) > 30:
            errors.append("Телефонът е твърде дълъг.")
        if not 8 <= len(password) <= 128:
            errors.append("Паролата трябва да е между 8 и 128 символа.")

        if not errors:
            user_id = repository.create_user(
                email, generate_password_hash(password), name, phone
            )
            if user_id is None:
                errors.append("Вече има акаунт с този имейл.")
            else:
                session["user_id"] = user_id
                session["user_name"] = name
                session["user_email"] = email
                return redirect(url_for("home"))

        return render_template("register.html", errors=errors, form=request.form)

    return render_template("register.html", errors=[], form={})


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = repository.get_user_by_email(email)
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            session["user_email"] = user["email"]
            session["is_admin"] = repository.is_admin(user["id"])
            return redirect(url_for("home"))
        error = "Грешен имейл или парола."

    return render_template("login.html", error=error)


@app.post("/logout")
def logout():
    session.pop("user_id", None)
    session.pop("user_name", None)
    session.pop("user_email", None)
    session.pop("is_admin", None)
    return redirect(url_for("home"))

@app.route("/checkout", methods=["GET", "POST"])
def checkout():
    cart = session.get("cart", {})
    if not cart:
        return redirect(url_for("cart_page"))

    products = repository.get_products_by_ids(int(k) for k in cart)
    items, total = build_cart(cart, products)

    if request.method == "GET":
        return render_template(
            "checkout.html", items=items, total=total, errors=[], form={}
        )

    errors = []
    contact_name = request.form.get("contact_name", "").strip()
    contact_email = request.form.get("contact_email", "").strip().lower()
    address = request.form.get("address", "").strip()
    phone = request.form.get("phone", "").strip()

    if not 2 <= len(contact_name) <= 100:
        errors.append("Въведи име (2-100 символа).")
    if "@" not in contact_email or len(contact_email) > 255:
        errors.append("Въведи валиден имейл.")
    if not 5 <= len(address) <= 500:
        errors.append("Въведи адрес за доставка (5-500 символа).")
    if not 5 <= len(phone) <= 30:
        errors.append("Въведи телефон за връзка.")

    part_request = None
    if request.form.get("want_part"):
        make = request.form.get("car_make", "").strip()
        model = request.form.get("car_model", "").strip()
        year = request.form.get("car_year", type=int)
        vin = request.form.get("vin", "").strip().upper() or None
        description = request.form.get("part_description", "").strip()

        if not make or len(make) > 50:
            errors.append("Въведи марка на автомобила (до 50 символа).")
        if not model or len(model) > 50:
            errors.append("Въведи модел на автомобила (до 50 символа).")
        if year is not None and not 1950 <= year <= 2100:
            errors.append("Годината на автомобила не е валидна.")
        if vin and not (len(vin) == 17 and vin.isalnum()):
            errors.append("VIN номерът е с 17 букви и цифри.")
        if not 5 <= len(description) <= 2000:
            errors.append("Опиши търсената част (5-2000 символа).")

        part_request = None
        if request.form.get("want_part"):
            part_request, part_errors = parse_part_request(request.form)
            errors.extend(part_errors)

    if not errors:
        token = secrets.token_urlsafe(32)
        try:
            repository.create_order(
                session.get("user_id"),
                contact_name,
                contact_email,
                token,
                {int(k): v for k, v in cart.items()},
                address,
                phone,
                part_request,
            )
        except repository.OrderError as e:
            errors.append(str(e))
        else:
            session.pop("cart", None)
            return redirect(url_for("order_done", token=token))

    return render_template(
        "checkout.html", items=items, total=total, errors=errors, form=request.form
    )


@app.get("/order/<token>")
def order_done(token):
    order = repository.get_order_by_token(token)
    if order is None:
        abort(404)
    return render_template("order.html", order=order)

@app.route("/part-request", methods=["GET", "POST"])
def part_request_page():
    if request.method == "GET":
        return render_template("part_request.html", errors=[], form={})

    errors = []
    name = request.form.get("contact_name", "").strip()
    email = request.form.get("contact_email", "").strip().lower()
    phone = request.form.get("contact_phone", "").strip() or None

    if not 2 <= len(name) <= 100:
        errors.append("Въведи име (2-100 символа).")
    if "@" not in email or len(email) > 255:
        errors.append("Въведи валиден имейл, за да можем да ти отговорим.")
    if phone and len(phone) > 30:
        errors.append("Телефонът е твърде дълъг.")

    data, part_errors = parse_part_request(request.form)
    errors.extend(part_errors)

    if errors:
        return render_template("part_request.html", errors=errors, form=request.form)

    repository.create_part_request(session.get("user_id"), name, email, phone, data)
    return redirect(url_for("part_request_sent"))


@app.get("/part-request/sent")
def part_request_sent():
    return render_template("part_request_sent.html")

@app.get("/admin/orders")
@admin_required
def admin_orders():
    return render_template("admin_orders.html", orders=repository.get_all_orders())


@app.get("/admin/orders/<int:order_id>")
@admin_required
def admin_order(order_id):
    order = repository.get_order_admin(order_id)
    if order is None:
        abort(404)
    return render_template("admin_order.html", order=order, statuses=ORDER_STATUSES)


@app.post("/admin/orders/<int:order_id>/status")
@admin_required
def admin_order_status(order_id):
    status = request.form.get("status")
    if status not in ORDER_STATUSES:
        abort(400)
    if repository.set_order_status(order_id, status) == 0:
        abort(404)
    return redirect(url_for("admin_order", order_id=order_id))


@app.get("/admin/requests")
@admin_required
def admin_requests():
    return render_template(
        "admin_requests.html",
        requests=repository.get_part_requests(),
        statuses=REQUEST_STATUSES,
    )


@app.post("/admin/requests/<int:request_id>/status")
@admin_required
def admin_request_status(request_id):
    status = request.form.get("status")
    if status not in REQUEST_STATUSES:
        abort(400)
    if repository.set_part_request_status(request_id, status) == 0:
        abort(404)
    return redirect(url_for("admin_requests"))

@app.get("/orders")
@login_required
def my_orders():
    orders = repository.get_orders_for_user(session["user_id"])
    return render_template("orders.html", orders=orders)

def product_form(product):
    categories = repository.get_categories()

    if request.method == "GET":
        form = {}
        if product:
            form = {
                "name": product["name"],
                "category_id": product["category_id"],
                "price": f"{product['price']:.2f}",
                "stock": product["stock"],
                "description": product["description"] or "",
                "attributes": "\n".join(
                    f"{a['name']}: {a['value']}" for a in product["attributes"]
                ),
            }
        return render_template(
            "admin_product_form.html",
            product=product, categories=categories, errors=[], form=form,
        )

    errors = []
    name = request.form.get("name", "").strip()
    description = request.form.get("description", "").strip() or None
    price = parse_price(request.form.get("price", ""))
    stock = request.form.get("stock", type=int)
    category_id = request.form.get("category_id", type=int)
    attributes, attr_errors = parse_attributes(request.form.get("attributes", ""))
    errors.extend(attr_errors)

    if not 2 <= len(name) <= 200:
        errors.append("Името е между 2 и 200 символа.")
    if description and len(description) > 2000:
        errors.append("Описанието е до 2000 символа.")
    if price is None:
        errors.append("Цената е число от 0 до 100000 с до 2 знака след запетаята.")
    if stock is None or not 0 <= stock <= 999999:
        errors.append("Наличността е цяло число от 0 до 999999.")
    if category_id not in {c["id"] for c in categories}:
        errors.append("Избери категория от списъка.")

    if errors:
        return render_template(
            "admin_product_form.html",
            product=product, categories=categories, errors=errors, form=request.form,
        )

    if product is None:
        repository.create_product(category_id, name, description, price, stock, attributes)
    else:
        if not repository.update_product(
            product["id"], category_id, name, description, price, stock, attributes
        ):
            abort(404)
    return redirect(url_for("admin_products"))


@app.get("/admin/products")
@admin_required
def admin_products():
    return render_template(
        "admin_products.html", products=repository.get_all_products_admin()
    )


@app.route("/admin/products/new", methods=["GET", "POST"])
@admin_required
def admin_product_new():
    return product_form(None)


@app.route("/admin/products/<int:product_id>/edit", methods=["GET", "POST"])
@admin_required
def admin_product_edit(product_id):
    product = repository.get_product_admin(product_id)
    if product is None:
        abort(404)
    return product_form(product)


@app.post("/admin/products/<int:product_id>/active")
@admin_required
def admin_product_active(product_id):
    active = 1 if request.form.get("active") == "1" else 0
    if repository.set_product_active(product_id, active) == 0:
        abort(404)
    return redirect(url_for("admin_products"))

@app.errorhandler(404)
def not_found(error):
    return render_template("404.html"), 404

if __name__ == "__main__":
    app.run(debug=True)