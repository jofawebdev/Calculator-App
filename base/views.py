import csv
from django.http import HttpResponse, HttpResponseNotAllowed
from django.shortcuts import render, redirect, get_object_or_404
from django.views import View
from django.views.generic import ListView
from django.contrib.auth import login, authenticate, logout
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from .forms import RegisterForm, LoginForm, UserUpdateForm, ProfileUpdateForm
from .models import Calculation, Subscription  # Import the Calculation and Subscription model

# NEW: For PDF Export
from reportlab.lib.pagesizes import letter, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from io import BytesIO

class CalculatorView(View):
    """
    Class-based view to handle calculator operations.
    GET: Renders calculator template
    POST: Processes calculation, saves to history (authenticated users), and returns result
    """
    template_name = 'base/calculator.html'
    
    # Mapping operations to their mathematical functions
    OPERATION_MAP = {
        'add': lambda x, y: x + y,
        'subtract': lambda x, y: x - y,
        'multiply': lambda x, y: x * y,
        'divide': lambda x, y: x / y if y != 0 else None
    }

    def get(self, request):
        """Render empty calculator form for GET requests"""
        return render(request, self.template_name)

    def post(self, request):
        """
        Process calculation form submission:
        1. Validate input numbers
        2. Validate operation
        3. Perform calculation
        4. Save to database (authenticated users)
        5. Return result or appropriate error
        """
        # Validate input numbers
        try:
            num1 = float(request.POST.get('number_one', '0'))
            num2 = float(request.POST.get('number_two', '0'))
            operation = request.POST.get('operation', '')
        except (TypeError, ValueError):
            return render(request, self.template_name, {
                'error': 'Invalid input: Please enter valid numbers',
                'number_one': request.POST.get('number_one', ''),
                'number_two': request.POST.get('number_two', ''),
                'operation': request.POST.get('operation', '')
            })

        # Validate operation
        if operation not in self.OPERATION_MAP:
            return render(request, self.template_name, {
                'error': 'Invalid operation selected',
                'number_one': num1,
                'number_two': num2,
                'operation': operation
            })

        # Perform calculation
        try:
            result = self.OPERATION_MAP[operation](num1, num2)
            
            # Handle division by zero
            if result is None:
                return render(request, self.template_name, {
                    'error': 'Division by zero is not allowed',
                    'number_one': num1,
                    'number_two': num2,
                    'operation': operation
                })
        except Exception as e:
            return render(request, self.template_name, {
                'error': f'Calculation error: {str(e)}',
                'number_one': num1,
                'number_two': num2,
                'operation': operation
            })

        # Save calculation to database for authenticated users
        if request.user.is_authenticated:
            Calculation.objects.create(
                user=request.user,
                num1=num1,
                num2=num2,
                operation=operation,
                result=result
            )

        # Return successful result
        return render(request, self.template_name, {
            'result': result,
            'operation_symbol': self.get_operation_symbol(operation)
        })

    def get_operation_symbol(self, operation):
        """Return mathematical symbol for given operation name"""
        return {
            'add': '+',
            'subtract': '-',
            'multiply': '*',
            'divide': '÷',
        }.get(operation, '')


class HistoryView(LoginRequiredMixin, ListView):
    """
    View to display calculation history for authenticated users.
    Requires login - redirects to login page if not authenticated.
    Displays paginated list of user's calculations (most recent first).
    Supports:
    - Search/filter via 'q' GET parameter across numbers, operation, and result.
    - Favourite status is displayed and toggleable via separate view.
    """
    model = Calculation
    template_name = 'base/history.html'
    context_object_name = 'calculations'  # Template variable name
    paginate_by = 10  # Show 10 calculations per page

    def get_queryset(self):
        """
        Return filtered queryset:
        - Only current user's calculations
        - Ordered by most recent first
        - Apply search filter if 'q' is present in GET parameters
        """
        queryset = Calculation.objects.filter(user=self.request.user).order_by('-created_at')
        
        # Search functionality: filter by expression or result
        search_query = self.request.GET.get('q', '').strip()
        if search_query:
            # Build a Q object to search across num1, num2, result (as string), and operation display
            q_filter = (
                Q(num1__icontains=search_query) |
                Q(num2__icontains=search_query) |
                Q(result__icontains=search_query) |
                Q(operation__icontains=search_query) |
                Q(notes__icontains=search_query) # NEW: include notes in search
            )
            # Additional search for operation symbols or names if needed
            # Since operation is stored as 'add', 'subtract', etc., we also search by display name.
            # We'll map the search term to possible operation choices if it matches.
            operation_display_map = {display.lower(): key for key, display in Calculation.OPERATION_CHOICES}
            if search_query.lower() in operation_display_map:
                q_filter |= Q(operation=operation_display_map[search_query.lower()])
            
            queryset = queryset.filter(q_filter)
        
        return queryset

    def get_context_data(self, **kwargs):
        """
        Add the search query to the context so the template can persist it
        in pagination links and display it in the search input.
        """
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        return context


class RegisterView(View):
    """
    Handles user registration:
    GET: Displays registration form
    POST: Processes registration data and creates new user
    """
    template_name = 'registration/register.html'
    form_class = RegisterForm

    def get(self, request):
        """Redirect authenticated users away from registration page"""
        if request.user.is_authenticated:
            return redirect('calculator')
        form = self.form_class()
        return render(request, self.template_name, {'form': form})
    
    def post(self, request):
        """Validate form and create new user account"""
        form = self.form_class(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Registration successful!")
            return redirect('calculator')
        return render(request, self.template_name, {'form': form})


class LoginView(View):
    """
    Handles user authentication:
    GET: Displays login form
    POST: Validates credentials and logs in user
    """
    template_name = 'registration/login.html'
    form_class = LoginForm

    def get(self, request):
        """Redirect authenticated users away from login page"""
        if request.user.is_authenticated:
            return redirect('calculator')
        form = self.form_class()
        return render(request, self.template_name, {'form': form})
    
    def post(self, request):
        """Authenticate user and create session"""
        form = self.form_class(request, data=request.POST)
        if form.is_valid():
            username = form.cleaned_data.get('username')
            password = form.cleaned_data.get('password')
            user = authenticate(username=username, password=password)

            if user is not None:
                login(request, user)
                messages.success(request, f"Welcome back, {username}!")
                return redirect('calculator')
        return render(request, self.template_name, {'form': form})


def logout_view(request):
    """
    Handles user logout:
    1. Ends user session
    2. Displays logout message
    3. Redirects to calculator
    """
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect('calculator')


@login_required
def profile(request):
    if request.method == 'POST':
        u_form = UserUpdateForm(request.POST, instance=request.user)
        p_form = ProfileUpdateForm(request.POST, request.FILES, instance=request.user.profile)


        if u_form.is_valid() and p_form.is_valid():
            u_form.save()
            p_form.save()
            messages.success(request, f'Your account has been updated!')
            return redirect('profile')
    else:
        u_form = UserUpdateForm(instance=request.user)
        p_form = ProfileUpdateForm(instance=request.user.profile)

    context = {
        'u_form': u_form,
        'p_form': p_form
    }

    return render(request, 'registration/profile.html', context)


# Footer Subscribe Form View
def subscribe(request):
    if request.method == 'POST':
        email = request.POST.get('email')
        # Basic Validation
        if email and '@' in email:
            # Save to database
            Subscription.objects.get_or_create(email=email)
            messages.success(request, 'Thanks for subscribing!')
        else:
            messages.error(request, 'Please enter a valid email address.')
    return redirect('calculator')



# ----- NEW: Delete Single Calculation View -----
@login_required
def delete_calculation(request, pk):
    """
    Handles deletion of a single calculation entry.
    - Only POST requests are allowed.
    - Verifies that the logged-in user owns the calculation.
    - Deletes the record and redirects to the history page with a success message.
    """
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])
    
    calculation = get_object_or_404(Calculation, pk=pk, user=request.user)
    calculation.delete()
    messages.success(request, "Calculation deleted successfully.")
    return redirect('history')



# ----- NEW: Toggle favourite status -----
@login_required
def toggle_favourite(request, pk):
    """
    Toggle the favourite flag of a calculation.
    - Only POST requests allowed.
    - Verifies ownership.
    - Redirects back to the history page.
    """
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])

    calculation = get_object_or_404(Calculation, pk=pk, user=request.user)
    calculation.favourite = not calculation.favourite
    calculation.save()
    
    status = "added to" if calculation.favourite else "removed from"
    messages.success(request, f"Calculation {status} favourites.")
    return redirect('history')


# ----- NEW: Clear all history -----
@login_required
def clear_history(request):
    """
    Delete all calculations belonging to the authenticated user.
    - Only POST requests allowed.
    - Requires confirmation via JS dialog on the frontend.
    - Redirects to the history page with a success message.
    """
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])

    count = Calculation.objects.filter(user=request.user).count()
    Calculation.objects.filter(user=request.user).delete()
    messages.success(request, f"All {count} calculations have been cleared.")
    return redirect('history')


# ===================== NEW: Update Notes =====================
@login_required
def update_note(request, pk):
    """
    Update the notes field of a calculation via POST.
    Expects 'notes' in POST data.
    """
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])
    
    calculation = get_object_or_404(Calculation, pk=pk, user=request.user)
    notes = request.POST.get('notes', '').strip()
    calculation.notes = notes if notes else None  # Store None if empty
    calculation.save()
    messages.success(request, "Note updated successfully.")
    return redirect('history')


# ===================== NEW: Export CSV =====================
@login_required
def export_csv(request):
    """
    Export user's calculation history as a CSV file.
    Respects the current search filter if 'q' is provided.
    """
    # Build queryset (same filtering as HistoryView)
    queryset = Calculation.objects.filter(user=request.user).order_by('-created_at')
    search_query = request.GET.get('q', '').strip()
    if search_query:
        q_filter = (
            Q(num1__icontains=search_query) |
            Q(num2__icontains=search_query) |
            Q(result__icontains=search_query) |
            Q(operation__icontains=search_query) |
            Q(notes__icontains=search_query)
        )
        operation_display_map = {display.lower(): key for key, display in Calculation.OPERATION_CHOICES}
        if search_query.lower() in operation_display_map:
            q_filter |= Q(operation=operation_display_map[search_query.lower()])
        queryset = queryset.filter(q_filter)

    # Create HttpResponse with CSV header
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="calculation_history.csv"'

    writer = csv.writer(response)
    # Write header row
    writer.writerow([
        'Expression',
        'Result',
        'Operation',
        'Timestamp',
        'Favourite',
        'Notes'
    ])

    # Write data rows
    for calc in queryset:
        expression = f"{calc.num1} {calc.get_operation_symbol()} {calc.num2}"
        operation_display = dict(Calculation.OPERATION_CHOICES).get(calc.operation, calc.operation)
        writer.writerow([
            expression,
            calc.result,
            operation_display,
            calc.created_at.strftime('%Y-%m-%d %H:%M:%S'),
            'Yes' if calc.favourite else 'No',
            calc.notes or ''
        ])

    return response


# ===================== NEW: Export PDF =====================
@login_required
def export_pdf(request):
    """
    Export user's calculation history as a PDF document.
    Uses ReportLab to generate a table with all entries.
    """
    # Build queryset (same as CSV)
    queryset = Calculation.objects.filter(user=request.user).order_by('-created_at')
    search_query = request.GET.get('q', '').strip()
    if search_query:
        q_filter = (
            Q(num1__icontains=search_query) |
            Q(num2__icontains=search_query) |
            Q(result__icontains=search_query) |
            Q(operation__icontains=search_query) |
            Q(notes__icontains=search_query)
        )
        operation_display_map = {display.lower(): key for key, display in Calculation.OPERATION_CHOICES}
        if search_query.lower() in operation_display_map:
            q_filter |= Q(operation=operation_display_map[search_query.lower()])
        queryset = queryset.filter(q_filter)

    # Create a BytesIO buffer for the PDF
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(letter),
                            rightMargin=30, leftMargin=30,
                            topMargin=30, bottomMargin=30)

    # Styles
    styles = getSampleStyleSheet()
    title_style = styles['Title']
    header_style = styles['Heading2']
    normal_style = styles['Normal']

    # Build content
    elements = []

    # Title
    elements.append(Paragraph("Calculation History", title_style))
    elements.append(Spacer(1, 12))
    if search_query:
        elements.append(Paragraph(f"Filtered by: {search_query}", normal_style))
        elements.append(Spacer(1, 12))

    # Prepare table data
    data = [
        ['Expression', 'Result', 'Operation', 'Timestamp', 'Favourite', 'Notes']
    ]
    for calc in queryset:
        expression = f"{calc.num1} {calc.get_operation_symbol()} {calc.num2}"
        operation_display = dict(Calculation.OPERATION_CHOICES).get(calc.operation, calc.operation)
        data.append([
            expression,
            str(calc.result),
            operation_display,
            calc.created_at.strftime('%Y-%m-%d %H:%M'),
            '✓' if calc.favourite else '',
            calc.notes or ''
        ])

    # Create table
    table = Table(data, repeatRows=1)  # Repeat header on each page
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
        ('TOPPADDING', (0, 0), (-1, 0), 8),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
        ('FONTSIZE', (0, 1), (-1, -1), 8),
        ('LEADING', (0, 1), (-1, -1), 10),
    ]))

    elements.append(table)
    doc.build(elements)

    # Get PDF data from buffer
    pdf = buffer.getvalue()
    buffer.close()

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="calculation_history.pdf"'
    response.write(pdf)
    return response