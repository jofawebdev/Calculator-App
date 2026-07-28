from django.contrib import admin
from .models import Calculation

@admin.register(Calculation)
class CalculationAdmin(admin.ModelAdmin):
    """
    Admin interface configuration for Calculation model
    - Displays relevant fields
    - Filters by user and operation
    - Search by numbers, result, and notes
    - Read-only timestamp
    - Now includes favourite status
    """
    list_display = ('user', 'expression', 'result', 'favourite', 'notes_preview', 'created_at')
    list_filter = ('user', 'operation', 'favourite')
    search_fields = ('num1', 'num2', 'result', 'notes')
    readonly_fields = ('created_at',)
    date_hierarchy = 'created_at'

    def expression(self, obj):
        """
        Custom column showing the calculation expression
        """
        return f"{obj.num1} {obj.get_operation_symbol()} {obj.num2}"
    expression.short_description = 'Calculation'
    
    
    def notes_preview(self, obj):
        """Truncate notes for display in list view"""
        if obj.notes:
            return obj.notes[:50] + ('...' if len(obj.notes) > 50 else '')
        return '-'
    notes_preview.short_description = 'Notes'
