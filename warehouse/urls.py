from django.urls import path
from . import views

urlpatterns = [
    path('inbound-approvals/',                      views.inbound_approvals,   name='inbound_approvals'),
    path('inbound-approvals/<int:pk>/approve/',     views.approve_inbound,     name='approve_inbound'),
    path('inbound-approvals/<int:pk>/reject/',      views.reject_inbound,      name='reject_inbound'),
    path('grns/',                                   views.grn_list,            name='grn_list'),
    path('grns/create/<int:inbound_pk>/',           views.grn_create,          name='grn_create'),
    path('grns/<int:pk>/',                          views.grn_detail,          name='grn_detail'),
    path('grns/<int:pk>/barcodes/',                 views.barcode_print,       name='barcode_print'),
    path('grns/<int:grn_pk>/add-charge/',           views.add_service_charge,  name='add_service_charge'),
    path('pallets/',                                views.pallet_list,         name='pallet_list'),
    path('pallets/<int:pk>/bin/',                   views.update_bin_location, name='update_bin'),
]
