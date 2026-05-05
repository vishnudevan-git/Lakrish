from django import forms
from django.forms import inlineformset_factory
from .models import Product, ProductVariant


def _bootstrap(form):
    for field in form.fields.values():
        field.widget.attrs.setdefault('class', 'form-control')


class ProductForm(forms.ModelForm):
    # Human-friendly stock entry
    pricing_mode_field = forms.CharField(widget=forms.HiddenInput(), required=False, initial='auto')
    stock_amount = forms.DecimalField(
        label='Total Stock', min_value=0, required=False,
        widget=forms.NumberInput(attrs={'placeholder': 'e.g. 100', 'step': '0.001'}),
        help_text='How much stock do you have in total?'
    )
    stock_unit = forms.ChoiceField(
        label='Stock Unit',
        choices=[
            ('kg', 'Kilograms (kg)'),
            ('g', 'Grams (g)'),
            ('litre', 'Litres (L)'),
            ('ml', 'Millilitres (ml)'),
            ('qty', 'Pieces / Quantity'),
        ],
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    price_per_kg = forms.DecimalField(
        label='Price per kg / litre / 100 pieces (₹)',
        min_value=0, required=False,
        widget=forms.NumberInput(attrs={'placeholder': 'e.g. 200', 'step': '0.01'}),
        help_text='Enter your selling price per kg, per litre, or per 100 pieces.'
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _bootstrap(self)
        # Pre-fill human fields from stored values
        if self.instance and self.instance.pk:
            ms = self.instance.master_stock_grams
            mu = self.instance.master_unit
            mp = self.instance.master_price_per_unit
            if ms and mu:
                if mu == 'g':
                    self.fields['stock_amount'].initial = ms / 1000
                    self.fields['stock_unit'].initial = 'kg'
                elif mu == 'ml':
                    self.fields['stock_amount'].initial = ms / 1000
                    self.fields['stock_unit'].initial = 'litre'
                else:
                    self.fields['stock_amount'].initial = ms
                    self.fields['stock_unit'].initial = 'qty'
            if mp:
                # Convert back to per-kg price
                if mu == 'g':
                    self.fields['price_per_kg'].initial = round(float(mp) * 1000, 2)
                elif mu == 'ml':
                    self.fields['price_per_kg'].initial = round(float(mp) * 1000, 2)
                else:
                    self.fields['price_per_kg'].initial = round(float(mp) * 100, 2)

    class Meta:
        model = Product
        fields = ['name', 'category', 'description', 'image']
        widgets = {'description': forms.Textarea(attrs={'rows': 3})}

    def save(self, commit=True):
        product = super().save(commit=False)
        from decimal import Decimal
        amount = self.cleaned_data.get('stock_amount') or 0
        unit = self.cleaned_data.get('stock_unit', 'kg')
        price_per_big = self.cleaned_data.get('price_per_kg') or 0

        # Convert to base units (grams/ml/qty)
        if unit == 'kg':
            product.master_stock_grams = int(float(amount) * 1000)
            product.master_unit = 'g'
            product.master_price_per_unit = Decimal(str(price_per_big)) / 1000
        elif unit == 'g':
            product.master_stock_grams = int(float(amount))
            product.master_unit = 'g'
            product.master_price_per_unit = Decimal(str(price_per_big)) / 1000
        elif unit == 'litre':
            product.master_stock_grams = int(float(amount) * 1000)
            product.master_unit = 'ml'
            product.master_price_per_unit = Decimal(str(price_per_big)) / 1000
        elif unit == 'ml':
            product.master_stock_grams = int(float(amount))
            product.master_unit = 'ml'
            product.master_price_per_unit = Decimal(str(price_per_big)) / 1000
        else:  # qty
            product.master_stock_grams = int(float(amount))
            product.master_unit = 'qty'
            product.master_price_per_unit = Decimal(str(price_per_big)) / 100

        # Save pricing mode from hidden field
        mode = self.cleaned_data.get('pricing_mode_field', 'auto')
        product.pricing_mode = mode if mode in ('auto', 'manual') else 'auto'

        if commit:
            product.save()
        return product


class ProductVariantForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _bootstrap(self)
        self.fields['is_active'].widget.attrs['class'] = 'form-check-input'

    class Meta:
        model = ProductVariant
        fields = ['label', 'selling_price', 'mrp', 'stock', 'unit_grams', 'is_active']
        widgets = {
            'label': forms.TextInput(attrs={'readonly': 'readonly', 'class': 'form-control bg-light'}),
            'selling_price': forms.NumberInput(attrs={'readonly': 'readonly', 'class': 'form-control bg-light'}),
            'mrp': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
            'stock': forms.NumberInput(attrs={'readonly': 'readonly', 'class': 'form-control bg-light'}),
            'unit_grams': forms.HiddenInput(),
        }


# Inline formset: up to 10 variants per product, at least 1 required
VariantFormSet = inlineformset_factory(
    Product, ProductVariant,
    form=ProductVariantForm,
    extra=1,
    min_num=1,
    validate_min=True,
    can_delete=True,
)


class ProductReviewForm(forms.ModelForm):
    class Meta:
        from .models import ProductReview
        model = ProductReview
        fields = ['rating', 'comment']
        widgets = {
            'rating': forms.NumberInput(attrs={'min': 1, 'max': 5, 'class': 'form-control'}),
            'comment': forms.Textarea(attrs={'rows': 3, 'class': 'form-control', 'placeholder': 'Write your review here...'}),
        }

