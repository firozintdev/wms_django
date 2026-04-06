from django.urls import path
from . import views

urlpatterns = [
    path('',           views.inbound_list,   name='inbound_list'),
    path('create/',    views.inbound_create, name='inbound_create'),
    path('<int:pk>/',  views.inbound_detail, name='inbound_detail'),
]
