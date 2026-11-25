from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from accounts.mixins import AdminRequiredMixin, CourseReadAccessMixin
from accounts.models import User
from venues.models import VenueType

from .forms import CourseForm
from .models import Course


class CourseListView(LoginRequiredMixin, ListView):
    model = Course
    template_name = "courses/course_list.html"
    context_object_name = "courses"
    paginate_by = 15

    def get_queryset(self):
        queryset = Course.objects.select_related("lecturer").prefetch_related(
            "required_facilities"
        )
        self.q = self.request.GET.get("q", "").strip()
        self.lecturer = self.request.GET.get("lecturer", "")

        if self.request.user.role == User.Role.LECTURER:
            queryset = queryset.filter(lecturer=self.request.user)
        if self.q:
            queryset = queryset.filter(title__icontains=self.q) | queryset.filter(
                code__icontains=self.q
            )
        if self.lecturer.isdigit():
            queryset = queryset.filter(lecturer_id=int(self.lecturer))
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            {
                "lecturers": User.objects.filter(role=User.Role.LECTURER),
                "venue_types": VenueType.choices,
                "q": self.q,
                "lecturer": self.lecturer,
                "query_items": [
                    (key, value)
                    for key, value in self.request.GET.items()
                    if key != "page"
                ],
            }
        )
        return context


class CourseDetailView(CourseReadAccessMixin, DetailView):
    model = Course
    template_name = "courses/course_detail.html"


class CourseCreateView(AdminRequiredMixin, CreateView):
    model = Course
    form_class = CourseForm
    template_name = "courses/course_form.html"
    success_url = reverse_lazy("courses:list")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"Course {self.object.code} created.")
        return response


class CourseUpdateView(AdminRequiredMixin, UpdateView):
    model = Course
    form_class = CourseForm
    template_name = "courses/course_form.html"
    success_url = reverse_lazy("courses:list")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"Course {self.object.code} updated.")
        return response


class CourseDeleteView(AdminRequiredMixin, DeleteView):
    model = Course
    template_name = "courses/course_confirm_delete.html"
    success_url = reverse_lazy("courses:list")

    def delete(self, request, *args, **kwargs):
        response = super().delete(request, *args, **kwargs)
        messages.success(request, f"Course {self.object.code} deleted.")
        return response
