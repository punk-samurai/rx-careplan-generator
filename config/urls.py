"""
URL 路由表：浏览器访问哪个地址 → 交给哪个函数处理。
就像餐厅前台：客人说"我要点菜"，前台把他带到对应的服务员那里。
"""
from django.urls import path

from orders import views

urlpatterns = [
    path("", views.index),                       # 首页：显示表单
    path("api/orders/", views.create_order),     # POST：提交病人信息，生成 care plan

    # TODO (Step 7, 你自己写): GET /api/orders/<id>/ → 拿之前生成的订单
]
