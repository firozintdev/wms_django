from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .models import Category, Material, PalletTagDefinition

@login_required
def material_list(request):
    if request.user.account:
        # materials = Material.objects.filter(account=request.user.account, is_deleted=False)
        materials = Material.objects.filter(account=request.user.account)
    else:
        # materials = Material.objects.filter(is_deleted=False)
        materials = Material.objects.all()
    return render(request, 'materials/list.html', {
        'materials': materials.select_related('category', 'account').prefetch_related('pallet_tags')
    })

@login_required
def material_create(request):
    if request.method == 'POST':
        material = Material.objects.create(
            account      = request.user.account,
            category_id  = request.POST['category_id'],
            name         = request.POST['name'],
            sku          = request.POST.get('sku', ''),
            product_type = request.POST['product_type'],
            description  = request.POST.get('description', ''),
            created_by   = request.user,
        )
        if material.is_pallet():
            for i in range(1, 7):
                label = request.POST.get(f'tag_{i}_label', '').strip()
                if label or i == 1:
                    PalletTagDefinition.objects.create(
                        material     = material,
                        tag_number   = i,
                        label        = label or f'Tag {i}',
                        is_mandatory = (i == 1),
                    )
        messages.success(request, f"Material '{material.name}' created successfully.")
        return redirect('/materials/')
    return render(request, 'materials/create.html', {
        'categories': Category.objects.all(),
        'tag_numbers': range(1, 7),
    })

@login_required
def material_detail(request, pk):
    material = get_object_or_404(Material, pk=pk)
    return render(request, 'materials/detail.html', {'material': material})


@login_required
def material_detail(request, pk):
    material = get_object_or_404(
        Material.objects.prefetch_related('pallet_tags','attribute_values__category_attribute'),
        pk=pk
    )
    return render(request, 'materials/detail.html', {'material': material})


# ─────────────────────────────────────────────────────────────
# CATEGORY MANAGEMENT (Admin only)
# ─────────────────────────────────────────────────────────────

@login_required
def category_list(request):
    """List all categories. Admin only."""
    if not request.user.is_staff:
        messages.error(request, "Access denied.")
        return redirect('/dashboard/')
    categories = Category.objects.prefetch_related('attributes').order_by('name')
    return render(request, 'materials/category_list.html', {'categories': categories})


@login_required
def category_create(request):
    """Create a new category with optional custom attributes. Admin only."""
    from django.utils.text import slugify

    if not request.user.is_staff:
        messages.error(request, "Access denied.")
        return redirect('/dashboard/')

    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        desc = request.POST.get('description', '').strip()

        if not name:
            messages.error(request, "Category name is required.")
            return redirect('/materials/categories/create/')

        # Auto-generate slug, ensure unique
        slug = slugify(name)
        base_slug = slug
        counter = 1
        from materials.models import Category as Cat
        while Cat.objects.filter(slug=slug).exists():
            slug = f"{base_slug}-{counter}"
            counter += 1

        from materials.models import CategoryAttribute
        cat = Category.objects.create(name=name, slug=slug, description=desc)

        # Save custom attributes
        attr_names   = request.POST.getlist('attr_name')
        attr_labels  = request.POST.getlist('attr_label')
        attr_types   = request.POST.getlist('attr_type')
        attr_required= request.POST.getlist('attr_required')

        for i, (aname, alabel, atype) in enumerate(zip(attr_names, attr_labels, attr_types)):
            if aname.strip() and alabel.strip():
                CategoryAttribute.objects.create(
                    category    = cat,
                    name        = aname.strip(),
                    label       = alabel.strip(),
                    attr_type   = atype,
                    is_required = str(i) in attr_required,
                    sort_order  = i,
                )

        messages.success(request, f"Category '{cat.name}' created with {cat.attributes.count()} attribute(s).")
        return redirect('/materials/categories/')

    from materials.models import CategoryAttribute
    attr_types = CategoryAttribute.AttrType.choices
    return render(request, 'materials/category_create.html', {'attr_types': attr_types})


@login_required
def category_edit(request, pk):
    """Edit an existing category. Admin only."""
    from materials.models import CategoryAttribute

    if not request.user.is_staff:
        messages.error(request, "Access denied.")
        return redirect('/dashboard/')

    cat = get_object_or_404(Category, pk=pk)

    if request.method == 'POST':
        cat.name        = request.POST.get('name', cat.name).strip()
        cat.description = request.POST.get('description', '').strip()
        cat.save(update_fields=['name', 'description'])

        # Delete existing attributes and rebuild
        cat.attributes.all().delete()

        attr_names   = request.POST.getlist('attr_name')
        attr_labels  = request.POST.getlist('attr_label')
        attr_types   = request.POST.getlist('attr_type')
        attr_required= request.POST.getlist('attr_required')

        for i, (aname, alabel, atype) in enumerate(zip(attr_names, attr_labels, attr_types)):
            if aname.strip() and alabel.strip():
                CategoryAttribute.objects.create(
                    category    = cat,
                    name        = aname.strip(),
                    label       = alabel.strip(),
                    attr_type   = atype,
                    is_required = str(i) in attr_required,
                    sort_order  = i,
                )

        messages.success(request, f"Category '{cat.name}' updated.")
        return redirect('/materials/categories/')

    attr_types = CategoryAttribute.AttrType.choices
    return render(request, 'materials/category_edit.html', {
        'cat':        cat,
        'attr_types': attr_types,
        'attributes': cat.attributes.order_by('sort_order'),
    })
