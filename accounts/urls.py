from django.urls import path
from . import views

urlpatterns = [
    path('login/',                     views.login_view,          name='login'),
    path('logout/',                    views.logout_view,         name='logout'),
    path('register/',                  views.register_view,       name='register'),
    path('manage/',                    views.account_list_view,   name='account_list'),
    path('<int:pk>/approve/',          views.account_approve_view,name='account_approve'),
    path('<int:pk>/reject/',           views.account_reject_view, name='account_reject'),
    path('sub-users/',                 views.subuser_list,        name='subuser_list'),
    path('sub-users/create/',          views.subuser_create,      name='subuser_create'),
    path('sub-users/<int:pk>/delete/', views.subuser_delete,      name='subuser_delete'),
    path('profile/',                   views.profile_view,        name='profile'),
    path('change-password/',           views.change_password,     name='change_password'),
]
