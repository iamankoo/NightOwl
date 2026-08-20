from app.outreach.template_renderer import extract_variables, render


def test_render_substitutes_known_variables():
    result = render("Hi {{recruiter.first_name}}, I am {{candidate.name}}.", {
        "recruiter.first_name": "Alex",
        "candidate.name": "Ada Lovelace",
    })

    assert result.text == "Hi Alex, I am Ada Lovelace."
    assert result.unresolved_variables == []


def test_render_reports_unresolved_variables_and_leaves_them_untouched():
    result = render("Hi {{recruiter.first_name}}, re {{role.title}}.", {"recruiter.first_name": "Alex"})

    assert result.unresolved_variables == ["role.title"]
    assert "{{role.title}}" in result.text


def test_render_does_not_execute_arbitrary_python():
    # {{__import__('os').system('echo hi')}} is not a valid
    # namespace.field placeholder, so it must be left completely inert.
    template = "{{__import__('os')}}"
    result = render(template, {"candidate.name": "Ada"})

    assert result.text == template


def test_empty_string_value_is_resolved_not_unresolved():
    result = render("Body: {{candidate.availability}}", {"candidate.availability": ""})

    assert result.text == "Body: "
    assert result.unresolved_variables == []


def test_missing_variable_reported_once_even_if_used_twice():
    result = render("{{role.title}} - {{role.title}}", {})

    assert result.unresolved_variables == ["role.title"]


def test_extract_variables_lists_each_placeholder_once_in_order():
    variables = extract_variables("{{candidate.name}} at {{company.name}} - {{candidate.name}}")

    assert variables == ["candidate.name", "company.name"]
