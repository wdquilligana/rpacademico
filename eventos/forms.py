from django import forms

from .recintos import PLANOS
from .services import CATEGORIAS


class EventoForm(forms.Form):
    nombre = forms.CharField(label="Nombre del evento", max_length=90,
                             widget=forms.TextInput(attrs={"placeholder": "Noche de Rock Andino"}))
    categoria = forms.ChoiceField(label="Categoría", choices=[("", "Selecciona")] + [(c, c) for c in CATEGORIAS])
    fecha = forms.DateTimeField(label="Fecha y hora", input_formats=["%Y-%m-%dT%H:%M"],
                                widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"))
    recinto = forms.CharField(label="Lugar del evento", max_length=80,
                              help_text="Escribe y elige de la lista: estadios, coliseos y teatros de todo Ecuador.",
                              widget=forms.TextInput(attrs={"placeholder": "Ej.: Coliseo General Rumiñahui", "list": "lista-recintos",
                                                            "autocomplete": "off"}))
    ciudad = forms.CharField(label="Ciudad", max_length=40, initial="Quito", widget=forms.TextInput(attrs={"list": "lista-ciudades"}))
    plano = forms.ChoiceField(label="Plano del lugar", choices=PLANOS, initial="escenario",
                              help_text="Es el mapa que verá el cliente para elegir sus asientos. Se llena solo al elegir un lugar de la lista.")
    organizador_id = forms.ChoiceField(label="Organizador (cuenta)", required=False,
                                       help_text="El organizador verá este evento en su portal.")
    afiche = forms.FileField(label="Afiche del evento", required=False,
                             help_text="JPG, PNG o WEBP de hasta 4 MB. Formato vertical recomendado (720 × 1008 px).",
                             widget=forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}))
    descripcion = forms.CharField(label="Descripción", required=False,
                                  widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Cuéntale al público de qué trata el evento"}))


    def clean_afiche(self):
        f = self.cleaned_data.get("afiche")
        if f:
            if f.content_type not in ("image/jpeg", "image/png", "image/webp"):
                raise forms.ValidationError("El afiche debe ser una imagen JPG, PNG o WEBP.")
            if f.size > 4 * 1024 * 1024:
                raise forms.ValidationError("El afiche no puede pesar más de 4 MB.")
        return f

    def __init__(self, *args, organizadores=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["organizador_id"].choices = [("", "Sin organizador asignado")] + [
            (str(o["_id"]), f"{o['empresa']} · {o['nombre']}{'' if o.get('activo') else ' (desactivado)'}") for o in organizadores]


class LocalidadForm(forms.Form):
    nombre = forms.CharField(label="Localidad", max_length=30,
                             widget=forms.TextInput(attrs={"placeholder": "General", "list": "lista-localidades", "autocomplete": "off"}))
    precio = forms.DecimalField(label="Precio ($)", min_value=0.5, decimal_places=2,
                                widget=forms.NumberInput(attrs={"step": "0.50", "placeholder": "25.00"}))
    aforo = forms.IntegerField(label="Aforo", min_value=1, widget=forms.NumberInput(attrs={"placeholder": "300"}))
    precio_minimo = forms.DecimalField(label="Precio mínimo ($)", min_value=0.5, decimal_places=2, required=False,
                                       help_text="Piso pactado con el organizador. Si lo dejas vacío es el 60% del precio.",
                                       widget=forms.NumberInput(attrs={"step": "0.50", "placeholder": "15.00"}))
