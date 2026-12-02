"""
URL routing table: which URL is handled by which function.
Like a restaurant host: a guest says "I'd like to order", and the host
walks them to the right waiter.
"""
from django.urls import path

from orders import views

urlpatterns = [
    path("", views.index),                       # Home page: shows the form
    path("api/orders/", views.create_order),     # POST: submit patient info, generate a care plan

    path("api/orders/<int:order_id>/", views.get_order)
]
