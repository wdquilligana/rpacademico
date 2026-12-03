from django import forms


class OrganizadorForm(forms.Form):
    empresa = forms.CharField(label="Productora o empresa", max_length=80,
                              widget=forms.TextInput(attrs={"placeholder": "Producciones Cóndor"}))
    nombre = forms.CharField(label="Responsable", max_length=80, widget=forms.TextInput(attrs={"placeholder": "Nombre y apellido"}))
    username = forms.CharField(label="Usuario para ingresar", max_length=30,
                               help_text="Minúsculas, sin espacios. Ej.: condor.producciones",
                               widget=forms.TextInput(attrs={"placeholder": "condor.producciones"}))
    password = forms.CharField(label="Contraseña temporal", required=False, min_length=8,
                               help_text="Mínimo 8 caracteres. Entrégala al organizador.",
                               widget=forms.TextInput(attrs={"placeholder": "Mínimo 8 caracteres"}))
    email = forms.EmailField(label="Correo", required=False, widget=forms.EmailInput(attrs={"placeholder": "contacto@productora.ec"}))
    telefono = forms.CharField(label="Teléfono", max_length=15, required=False)
    ruc = forms.CharField(label="RUC", max_length=13, required=False)
