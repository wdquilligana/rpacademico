from django import forms

from .services import TIPOS_SOLICITUD


class ClienteForm(forms.Form):
    cedula = forms.CharField(label="Cédula", max_length=10, min_length=10,
                             widget=forms.TextInput(attrs={"placeholder": "1712345675", "inputmode": "numeric"}))
    nombres = forms.CharField(label="Nombres", max_length=60, widget=forms.TextInput(attrs={"placeholder": "María José"}))
    apellidos = forms.CharField(label="Apellidos", max_length=60, widget=forms.TextInput(attrs={"placeholder": "Pérez Andrade"}))
    email = forms.EmailField(label="Correo electrónico", widget=forms.EmailInput(attrs={"placeholder": "nombre@correo.com"}))
    telefono = forms.CharField(label="Teléfono", max_length=15, required=False,
                               widget=forms.TextInput(attrs={"placeholder": "0991234567"}))
    ciudad = forms.CharField(label="Ciudad", max_length=40, required=False, initial="Quito")


class SolicitudForm(forms.Form):
    cliente = forms.ChoiceField(label="Cliente")
    tipo = forms.ChoiceField(label="Tipo", choices=list(TIPOS_SOLICITUD.items()))
    prioridad = forms.ChoiceField(label="Prioridad", choices=[("media", "Media"), ("alta", "Alta"), ("baja", "Baja")])
    venta = forms.CharField(label="Código de la compra", required=False, max_length=12,
                            help_text="Obligatorio para reembolsos (ej. V-000123).",
                            widget=forms.TextInput(attrs={"placeholder": "V-000123"}))
    asunto = forms.CharField(label="Asunto", max_length=120,
                             widget=forms.TextInput(attrs={"placeholder": "No podré asistir al concierto"}))
    detalle = forms.CharField(label="Detalle", required=False, widget=forms.Textarea(attrs={"rows": 4}))

    def __init__(self, *args, clientes=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["cliente"].choices = [("", "Selecciona un cliente")] + [
            (str(c["_id"]), f"{c['apellidos']} {c['nombres']} · {c['cedula']}") for c in clientes]
