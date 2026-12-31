from django import forms
from django.core.exceptions import ValidationError
from django.db import connections
from django.utils import timezone
from .models import AuthorizedArea, BiometricLog, Leave
from accounts.models import User

class LeaveRequestForm(forms.ModelForm):
    leave_type = forms.ChoiceField(
        choices=[
            ('casual', 'Casual Leave'),
            ('sick', 'Sick Leave'),
            ('privilege', 'Privilege Leave'),
            # ('unpaid', 'Unpaid Leave'),
        ],
        widget=forms.Select(attrs={'class': 'form-select'})
    )

    class Meta:
        model = Leave
        fields = ['start_date', 'end_date', 'reason', 'leave_type', 'supporting_document', 'contact_during_leave']
        widgets = {
            'start_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'end_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'reason': forms.Textarea(attrs={'rows': 4, 'class': 'form-control'}),
            'contact_during_leave': forms.TextInput(attrs={'class': 'form-control'}),
            'supporting_document': forms.ClearableFileInput(attrs={'class': 'form-control'}),
        }

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get('start_date')
        end = cleaned.get('end_date')

        if start and end and end < start:
            raise forms.ValidationError("End date cannot be earlier than start date.")

        today = timezone.localdate()
        if start and start < today:
            raise forms.ValidationError("Start date cannot be in the past.")

        return cleaned


class HRAddAttendanceForm(forms.ModelForm):
    # allow choosing an existing user or entering employee_id directly
    user = forms.ModelChoiceField(queryset=User.objects.all(), required=False, widget=forms.Select(attrs={'class':'form-select'}))

    class Meta:
        model = BiometricLog
        fields = ['user', 'employee_id', 'punch_date', 'punch_time', 'status', 'hr_reason']
        widgets = {
            'employee_id': forms.TextInput(attrs={'class':'form-control'}),
            'punch_date': forms.DateInput(attrs={'type':'date', 'class':'form-control'}),
            'punch_time': forms.TimeInput(attrs={'type':'time', 'class':'form-control'}),
            'status': forms.Select(choices=[('IN','IN'),('OUT','OUT')], attrs={'class':'form-select'}),
            'hr_reason': forms.Textarea(attrs={'class':'form-control', 'rows':3}),
        }

    def clean(self):
        cleaned = super().clean()
        eid = cleaned.get('employee_id')
        user = cleaned.get('user')
        if not eid and not user:
            raise forms.ValidationError('Please provide either an employee or employee id.')
        # if user is provided but employee_id blank, populate employee_id
        if user and not eid:
            try:
                cleaned['employee_id'] = getattr(user, 'employee_id', '')
            except Exception:
                pass
        return cleaned


class EmployeeAttendanceRequestForm(forms.ModelForm):
    """Employee marks attendance when not in the office."""
    latitude = forms.FloatField(
        required=True,
        widget=forms.HiddenInput(),
        error_messages={'required': 'Location is required to mark attendance.'}
    )
    longitude = forms.FloatField(
        required=True,
        widget=forms.HiddenInput(),
        error_messages={'required': 'Location is required to mark attendance.'}
    )
    location_accuracy = forms.FloatField(
        required=True,
        widget=forms.HiddenInput(),
        error_messages={'required': 'Location accuracy is required.'}
    )

    class Meta:
        model = BiometricLog
        fields = [
            'latitude', 'longitude', 'location_accuracy',
        ]

    def clean(self):
        cleaned = super().clean()
        latitude = cleaned.get('latitude')
        longitude = cleaned.get('longitude')
        accuracy = cleaned.get('location_accuracy')
        if latitude is not None and not -90 <= latitude <= 90:
            self.add_error('latitude', 'Latitude must be between -90 and 90 degrees.')
        if longitude is not None and not -180 <= longitude <= 180:
            self.add_error('longitude', 'Longitude must be between -180 and 180 degrees.')
        if accuracy is not None and not 0 <= accuracy <= 300:
            self.add_error(
                'location_accuracy',
                'Location must be accurate to within 300 meters. Please try again.',
            )

        return cleaned


class AuthorizedAreaForm(forms.ModelForm):
    class Meta:
        model = AuthorizedArea
        fields = ['areaName', 'latitude', 'longitude', 'radius']
        widgets = {
            'areaName': forms.TextInput(attrs={'class':'form-control'}),
            'latitude': forms.TextInput(attrs={'class': 'form-control', 'inputmode': 'decimal'}),
            'longitude': forms.TextInput(attrs={'class': 'form-control', 'inputmode': 'decimal'}),
            'radius': forms.NumberInput(attrs={'class':'form-control', 'step':'any'}),
        }

    def validate_unique(self):
        area_name = self.cleaned_data.get('areaName')
        if not area_name:
            return

        database_alias = self.instance._state.db or 'default'
        connection = connections[database_alias]
        connection.ensure_connection()
        collection = connection.connection[AuthorizedArea._meta.db_table]
        query = {'areaName': area_name}
        exclude_self = {}
        if self.instance.pk is not None:
            exclude_self['id'] = {'$ne': self.instance.pk}
        query.update(exclude_self)

        if collection.find_one(query, {'_id': 1}):
            self.add_error(
                'areaName',
                ValidationError(
                    'An authorized area with this name already exists.',
                    code='unique',
                ),
            )

        latitude = self.cleaned_data.get('latitude')
        longitude = self.cleaned_data.get('longitude')
        if latitude is None or longitude is None:
            return

        coordinate_query = {
            'latitude': latitude,
            'longitude': longitude,
            **exclude_self,
        }
        if collection.find_one(coordinate_query, {'_id': 1}):
            duplicate_coordinates = ValidationError(
                'An authorized area already uses these coordinates.',
                code='unique',
            )
            self.add_error('latitude', duplicate_coordinates)
            self.add_error('longitude', duplicate_coordinates)