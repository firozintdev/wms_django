from django.urls import path
from . import views

urlpatterns = [
    path('invoices/',                    views.invoice_list,        name='invoice_list'),
    path('invoices/generate/',           views.generate_invoice_ui, name='generate_invoice'),
    path('invoices/<int:pk>/',           views.invoice_detail,      name='invoice_detail'),
    path('invoices/<int:pk>/pdf/',       views.invoice_pdf,         name='invoice_pdf'),
    path('service-notes/',               views.service_notes,       name='service_notes'),
    path('pricing/',                     views.pricing_list,        name='pricing_list'),
    path('pricing/create/<int:account_id>/', views.pricing_create,     name='pricing_create'),
    path('extra-charges/',                   views.extra_charges_list,  name='extra_charges'),
    path('invoices/<int:pk>/delete/', views.invoice_delete, name='invoice_delete'),
    path('invoices/<int:pk>/mark-paid/', views.invoice_mark_paid, name='invoice_mark_paid'),
]
