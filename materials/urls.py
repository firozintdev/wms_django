from django.urls import path
from . import views

urlpatterns = [
    # Materials
    path('',              views.material_list,    name='material_list'),
    path('create/',       views.material_create,  name='material_create'),
    path('<int:pk>/',     views.material_detail,  name='material_detail'),

    # Categories (Admin)
    path('categories/',              views.category_list,   name='category_list'),
    path('categories/create/',       views.category_create, name='category_create'),
    path('categories/<int:pk>/edit/',views.category_edit,   name='category_edit'),
]
