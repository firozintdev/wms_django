from django.urls import path
from . import views

urlpatterns = [
    path('',                   views.dispatch_list,    name='dispatch_list'),
    path('create/',            views.dispatch_create,  name='dispatch_create'),
    path('<int:pk>/',          views.dispatch_detail,  name='dispatch_detail'),
    path('<int:pk>/confirm/',  views.dispatch_confirm, name='dispatch_confirm'),
    path('<int:pk>/print/',    views.dispatch_print,   name='dispatch_print'),
]
