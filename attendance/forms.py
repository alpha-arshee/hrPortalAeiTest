from django import forms
from django.utils import timezone
from .models import BiometricLog, Leave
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
    punch_time = forms.TimeField(
        required=False,
        widget=forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
        help_text='Optional: Leave blank to use current time'
    )
    punch_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
        help_text='Optional: Leave blank to use current date'
    )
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
            'punch_date', 'punch_time', 'latitude', 'longitude', 'location_accuracy',
        ]
        widgets = {
            'punch_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
        }

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get('punch_date'):
            cleaned['punch_date'] = timezone.localdate()
        if not cleaned.get('punch_time'):
            cleaned['punch_time'] = timezone.localtime().time().replace(microsecond=0)

        accuracy = cleaned.get('location_accuracy')
        if accuracy is not None and not 0 <= accuracy <= 100:
            self.add_error(
                'location_accuracy',
                'Location must be accurate to within 100 meters. Please try again.',
            )

        return cleaned


