from django.urls import path
from . import views
from django.contrib.auth import views as auth_views
from .views import request_leave

app_name = 'attendance'

urlpatterns = [
    # Authentication URLs
    path('user_attendance_dashboard/', views.user_attendance_dashboard, name='user_attendance_dashboard'),

    # Leave request URL
    path('leave/request/', request_leave, name='leave_request'),
    path('hr/biometric_logs/', views.hr_biometric_logs_view, name='hr_biometric_logs'),
    path('hr/biometric_logs/fetch/', views.fetch_biometric_data_view, name='fetch_biometric_data'),
    path('hr/add_attendance/', views.hr_add_attendance, name='hr_add_attendance'),
    path('hr/mark_holiday/', views.hr_mark_holiday, name='hr_mark_holiday'),
    path('hr/employee_attendance_log/', views.employee_attendance_log_view, name='employee_attendance_log'),
    path('hr/employee/<int:user_id>/', views.employee_attendance_detail_view, name='employee_attendance_detail'),
    # HR leave requests management
    path('hr/leave_requests/', views.hr_leave_requests, name='hr_leave_requests'),
    path('hr/leave/<int:leave_id>/approve/', views.approve_leave, name='approve_leave'),
    path('hr/leave/<int:leave_id>/reject/', views.reject_leave, name='reject_leave'),
    
    # Employee attendance marking
    path('request/', views.request_attendance, name='request_attendance'),
    path('my_requests/', views.my_attendance_requests, name='my_attendance_requests'),
    path('authorized_areas/', views.authorizedAreaView, name='authorized_areas_list'),
    path('authorized_areas/location-preview/', views.authorized_area_location_preview, name='authorized_area_location_preview'),
    path('authorized_areas/<int:area_id>/', views.authorized_area_detail, name='authorized_area_detail'),
    path('authorized_areas/<int:area_id>/users/', views.manage_authorized_area_users, name='manage_authorized_area_users'),
    path('authorized_areas/<int:area_id>/users/<int:user_id>/', views.update_authorized_area_user, name='update_authorized_area_user'),
    path('authorized_areas/<int:area_id>/edit/', views.edit_authorized_area, name='edit_authorized_area'),
    path('authorized_areas/<int:area_id>/delete/', views.delete_authorized_area, name='delete_authorized_area'),
]