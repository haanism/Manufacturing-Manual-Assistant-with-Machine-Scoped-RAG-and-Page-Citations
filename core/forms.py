from django import forms
from django.contrib.auth.models import User, Group

class UserRegistrationForm(forms.ModelForm):
    """
    Registration form for new factory personnel.
    Defaults newly registered users to the Engineer role.
    """
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'w-full pl-9 pr-4 py-2.5 rounded-xl border border-slate-200 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none transition',
            'placeholder': '••••••••',
            'autocomplete': 'new-password'
        }),
        min_length=6,
        required=True,
        label="Passcode / Password",
        help_text="Minimum 6 characters"
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'w-full pl-9 pr-4 py-2.5 rounded-xl border border-slate-200 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none transition',
            'placeholder': '••••••••',
            'autocomplete': 'new-password'
        }),
        min_length=6,
        required=True,
        label="Confirm Passcode"
    )

    class Meta:
        model = User
        fields = ['username', 'first_name', 'last_name', 'email']
        widgets = {
            'username': forms.TextInput(attrs={
                'class': 'w-full pl-9 pr-4 py-2.5 rounded-xl border border-slate-200 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none transition',
                'placeholder': 'e.g. jdoe_engineer',
                'autocomplete': 'username'
            }),
            'first_name': forms.TextInput(attrs={
                'class': 'w-full pl-9 pr-4 py-2.5 rounded-xl border border-slate-200 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none transition',
                'placeholder': 'First Name'
            }),
            'last_name': forms.TextInput(attrs={
                'class': 'w-full pl-9 pr-4 py-2.5 rounded-xl border border-slate-200 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none transition',
                'placeholder': 'Last Name'
            }),
            'email': forms.EmailInput(attrs={
                'class': 'w-full pl-9 pr-4 py-2.5 rounded-xl border border-slate-200 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none transition',
                'placeholder': 'engineer@layertech.com'
            }),
        }

    def clean_username(self):
        username = self.cleaned_data.get('username', '').strip()
        if not username:
            raise forms.ValidationError("Username is required.")
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("This username is already registered. Please choose another badge ID.")
        return username

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        confirm_password = cleaned_data.get('confirm_password')

        if password and confirm_password and password != confirm_password:
            self.add_error('confirm_password', "Passwords do not match. Please re-enter identical passcodes.")

        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data['password'])
        if commit:
            user.save()
            # Ensure Engineer group exists and assign it
            engineer_group, _ = Group.objects.get_or_create(name='Engineer')
            user.groups.add(engineer_group)
        return user


class RoleAssignmentForm(forms.Form):
    """
    Admin form to change user roles among Administrator, Supervisor, and Engineer.
    """
    user_id = forms.IntegerField(required=True)
    role = forms.ChoiceField(
        choices=[
            ('Engineer', 'Engineer'),
            ('Supervisor', 'Supervisor'),
            ('Administrator', 'Administrator'),
        ],
        required=True
    )
