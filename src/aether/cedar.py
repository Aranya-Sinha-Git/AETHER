"""Public fictional Cedar handbook and question records, split by rule family."""

# Each entry is a distinct rule family. Limits are fictional and have no external source.
_DATA = [
    ('gpu_student', 'GPU reservation', 'students', '2 hours', '3 hours', 'staff', '6 hours'),
    ('gpu_staff', 'GPU reservation', 'staff', '6 hours', '6 hours', 'students', '2 hours'),
    ('cpu_batch', 'CPU batch runtime', 'students', '8 hours', '8 hours', 'teaching staff', '12 hours'),
    ('storage_home', 'home storage quota', 'students', '20 GB', '20 GB', 'staff', '50 GB'),
    ('storage_scratch', 'scratch storage retention', 'users', '7 days', '7 days', 'approved projects', '14 days'),
    ('login_idle', 'interactive login idle limit', 'users', '30 minutes', '30 minutes', 'accessible sessions', '60 minutes'),
    ('jobs_queued', 'queued job limit', 'students', '10 jobs', '10 jobs', 'staff', '20 jobs'),
    ('jobs_running', 'running job limit', 'students', '4 jobs', '4 jobs', 'staff', '8 jobs'),
    ('backup_retention', 'backup retention', 'home directories', '14 days', '14 days', 'project directories', '30 days'),
    ('account_expiry', 'account grace period', 'graduating students', '30 days', '30 days', 'staff retirees', '60 days'),
    ('network_upload', 'external upload limit', 'students', '5 GB', '5 GB', 'staff', '10 GB'),
    ('support_reply', 'support response target', 'normal requests', '3 working days', '3 working days', 'urgent outages', '1 working day'),
    ('password_age', 'service token lifetime', 'users', '90 days', '90 days', 'automation accounts', '30 days'),
    ('audit_retention', 'audit log retention', 'standard systems', '60 days', '60 days', 'restricted systems', '90 days'),
    ('booking_window', 'booking advance window', 'students', '7 days', '7 days', 'staff', '14 days'),
    ('cancel_window', 'reservation cancellation notice', 'standard bookings', '2 hours', '2 hours', 'teaching bookings', '4 hours'),
    ('project_members', 'project membership limit', 'standard projects', '10 people', '10 people', 'teaching projects', '30 people'),
    ('file_size', 'file upload size limit', 'students', '2 GB', '2 GB', 'staff', '5 GB'),
    ('archive_age', 'inactive project archive delay', 'standard projects', '90 days', '90 days', 'teaching projects', '180 days'),
    ('maintenance', 'maintenance notice', 'planned maintenance', '48 hours', '48 hours', 'emergency maintenance', '0 hours'),
]


def _make(row, index):
    key, topic, subject, v1, v2, other, exception = row
    return {'id': key, 'family': ('gpu_reservation' if key in ('gpu_student', 'gpu_staff') else key), 'split': 'development' if index < 16 else 'held_out',
            'topic': topic, 'subject': subject, 'values': {'v1': v1, 'v2': v2},
            'exception_subject': other, 'exception_value': exception,
            'passage_ids': {'v1': f'v1.{key}', 'v2': f'v2.{key}'},
            'questions': {
                'direct': f'What is the {topic} for {subject}?',
                'paraphrase': f'For {subject}, what limit applies to {topic}?',
                'near_miss': f'Is the {topic} for {subject} {exception}?',
                'exception': f'What is the {topic} for {other}?',
            }}


RULES = tuple(_make(row, i) for i, row in enumerate(_DATA))


def passage(version, rule):
    value = rule['values'][version]
    # Student GPU exception follows its changed v2 rule too.
    exception = '3 hours' if version == 'v2' and rule['id'] == 'gpu_staff' else rule['exception_value']
    return f"For {rule['subject']}, {rule['topic']} is {value}. For {rule['exception_subject']}, it is {exception}."


def answers(version, rule_id, question_type='direct', *, rules=RULES):
    rule = next(r for r in rules if r['id'] == rule_id)
    value = rule['values'][version]
    exception = '3 hours' if version == 'v2' and rule_id == 'gpu_staff' else rule['exception_value']
    if question_type == 'near_miss':
        return f"{'Yes' if value == exception else 'No'}; the limit for {rule['subject']} is {value}."
    if question_type == 'exception':
        return exception
    if question_type not in ('direct', 'paraphrase'):
        raise ValueError('Unknown question type')
    return value


def validate():
    assert len({r['id'] for r in RULES}) == len(RULES)
    assert all(len({r['split'] for r in RULES if r['family'] == family}) == 1 for family in {r['family'] for r in RULES})
    for r in RULES:
        assert set(r['questions']) == {'direct', 'paraphrase', 'near_miss', 'exception'}
        for version in ('v1', 'v2'):
            assert r['passage_ids'][version] == f"{version}.{r['id']}"
            assert passage(version, r)
            for kind in r['questions']:
                assert answers(version, r['id'], kind)

