from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.models import User
from catalog.models import Cart, CartItem, Category, Product

from .models import Order, OrderItem


class OrderEndpointsTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="customer",
            email="customer@example.com",
            password="test-password",
            phone="1234567890",
        )
        self.category = Category.objects.create(name="Books", slug="books")
        self.product = Product.objects.create(
            category=self.category,
            title="Django Handbook",
            description="A guide",
            price="25.50",
            sku="DJANGO-001",
            is_active=True,
        )
        self.cart = Cart.objects.create()
        CartItem.objects.create(cart=self.cart, product=self.product, quantity=2)
        self.client.force_authenticate(user=self.user)

    def test_checkout_creates_order_and_clears_cart(self):
        response = self.client.post(
            reverse("order_list"),
            {
                "cart_id": str(self.cart.cart_id),
                "shipping_address": {"city": "Lagos", "line1": "1 Main Street"},
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        order = Order.objects.get(user=self.user)
        self.assertEqual(order.total, 51)
        self.assertEqual(order.shipping_address["city"], "Lagos")
        self.assertEqual(self.cart.items.count(), 0)
        self.assertEqual(
            response.json()["items"][0]["product_title"],
            "Django Handbook",
        )
        self.assertEqual(response.json()["items"][0]["price"], 25.5)
        self.assertEqual(response.json()["items"][0]["line_total"], 51)

    def test_empty_cart_cannot_be_checked_out(self):
        self.cart.items.all().delete()

        response = self.client.post(
            reverse("order_list"),
            {"cart_id": str(self.cart.cart_id)},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(Order.objects.exists())

    def test_order_list_only_contains_current_users_orders(self):
        own_order = Order.objects.create(user=self.user, total="51.00")
        OrderItem.objects.create(
            order=own_order,
            product=self.product,
            product_title=self.product.title,
            quantity=2,
            price=self.product.price,
        )
        other_user = User.objects.create_user(
            username="other",
            email="other@example.com",
            password="test-password",
            phone="0987654321",
        )
        Order.objects.create(user=other_user, total="25.50")

        response = self.client.get(reverse("order_list"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 1)
        self.assertEqual(response.json()[0]["id"], own_order.id)

    def test_user_cannot_retrieve_another_users_order(self):
        other_user = User.objects.create_user(
            username="other",
            email="other@example.com",
            password="test-password",
            phone="0987654321",
        )
        order = Order.objects.create(user=other_user)

        response = self.client.get(
            reverse("order_detail", kwargs={"pk": order.pk})
        )

        self.assertEqual(response.status_code, 404)

    def test_customer_can_cancel_pending_order(self):
        order = Order.objects.create(user=self.user, total="51.00")

        response = self.client.post(
            reverse("order_cancel", kwargs={"pk": order.pk})
        )

        self.assertEqual(response.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.CANCELLED)
        self.assertEqual(response.json()["status"], Order.Status.CANCELLED)

    def test_customer_must_be_authenticated_to_cancel_order(self):
        order = Order.objects.create(user=self.user, total="51.00")
        self.client.force_authenticate(user=None)

        response = self.client.post(
            reverse("order_cancel", kwargs={"pk": order.pk})
        )

        self.assertEqual(response.status_code, 401)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PENDING)

    def test_customer_cannot_cancel_non_pending_order(self):
        order = Order.objects.create(
            user=self.user,
            status=Order.Status.SHIPPED,
            total="51.00",
        )

        response = self.client.post(
            reverse("order_cancel", kwargs={"pk": order.pk})
        )

        self.assertEqual(response.status_code, 400)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.SHIPPED)

    def test_customer_cannot_cancel_another_users_order(self):
        other_user = User.objects.create_user(
            username="other",
            email="other@example.com",
            password="test-password",
            phone="0987654321",
        )
        order = Order.objects.create(user=other_user, total="51.00")

        response = self.client.post(
            reverse("order_cancel", kwargs={"pk": order.pk})
        )

        self.assertEqual(response.status_code, 404)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PENDING)

    def test_checkout_requires_authentication(self):
        self.client.force_authenticate(user=None)

        response = self.client.post(
            reverse("order_list"),
            {"cart_id": str(self.cart.cart_id)},
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    def test_cart_with_inactive_product_cannot_be_checked_out(self):
        self.product.is_active = False
        self.product.save(update_fields=["is_active"])

        response = self.client.post(
            reverse("order_list"),
            {"cart_id": str(self.cart.cart_id)},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(Order.objects.exists())
        self.assertEqual(self.cart.items.count(), 1)
