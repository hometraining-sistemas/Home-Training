import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from lib.activities import weekly_sessions, save_session_capacities
from lib.utils import TZ, today_cl
from lib.whatsapp import build_message, build_activity_message, parse_lists

ROOT = Path(__file__).resolve().parents[1]
BLOCKS = [{'id': 'block', 'name': 'A', 'start_time': '08:00:00', 'end_time': '09:30:00',
           'capacity': 3, 'weekdays': [1, 2, 3, 4, 5, 6, 7], 'teacher_id': None}]
STUDENTS = [{'id': 'juan', 'nickname': 'Juan', 'full_name': 'Juan Pérez'},
            {'id': 'ana', 'nickname': 'Ana', 'full_name': 'Ana López'}]


class Query:
    def __init__(self, db, table):
        self.db, self.table = db, table
        self.filters = []
        self.mutation = None

    def select(self, *args, **kwargs):
        return self

    def eq(self, key, value):
        self.filters.append(lambda row: row.get(key) == value if key in row else True)
        return self

    def in_(self, key, values):
        self.filters.append(lambda row: row.get(key) in values if key in row else True)
        return self

    def update(self, values):
        self.mutation = values
        return self

    def __getattr__(self, name):
        return lambda *args, **kwargs: self

    def execute(self):
        self.db.queries.append(self.table)
        rows = [r for r in self.db.rows.get(self.table, []) if all(f(r) for f in self.filters)]
        if self.mutation:
            for row in rows:
                row.update(self.mutation)
        return SimpleNamespace(data=rows)


class FakeDB:
    def __init__(self):
        self.queries, self.imports = [], []
        self.rows = {
            'blocks': BLOCKS,
            'activities': [{'id': 'spinning', 'name': 'Spinning'}],
            'students': STUDENTS,
            'block_sessions': [{'id': 'open-session', 'block_id': 'block', 'capacity': 3, 'blocks': dict(BLOCKS[0])}],
            'activity_sessions': [{'id': 'spin-session', 'activity_id': 'spinning', 'capacity': 3, 'duration_minutes': 60,
                                   'starts_at': datetime.combine(today_cl(), datetime.min.time(), TZ).replace(hour=18).isoformat(),
                                   'teacher_id': None, 'activities': {'name': 'Spinning'}, 'profiles': None}],
        }

    def table(self, name):
        return Query(self, name)

    def rpc(self, name, values):
        assert name == 'import_registration_lists'
        self.imports.append(values)
        # Simula el resultado sin volver a agregar filas al siguiente render.
        self.rows['enrollments'] = [{'block_session_id': e['session_id'], 'student_id': e['student_id'], 'status': 'enrolled'}
                                    for e in values['p_entries'] if e['kind'] == 'open_box']
        return SimpleNamespace(execute=lambda: SimpleNamespace(data={'inserted': len(values['p_entries']), 'skipped': 0}))


class ParserTests(unittest.TestCase):
    def test_mixed_lists_keep_their_activity_date_hour_and_names(self):
        day = date(2026, 11, 13)
        openbox = build_message(day, BLOCKS).replace('1.', '1. Juan', 1)
        spinning = build_activity_message('Spinning', datetime(2026, 11, 14, 18), 3).replace('1.', '1. Ana', 1)
        lists = parse_lists(openbox + '\n\n' + spinning, {'08:00': 'A'}, {'A'}, day)
        self.assertEqual(len(lists), 2)
        self.assertEqual((lists[0]['kind'], lists[0]['date'], lists[0]['entries'][0]['name']), ('open_box', day, 'Juan'))
        self.assertEqual((lists[1]['activity'], lists[1]['date'], lists[1]['time']), ('Spinning', date(2026, 11, 14), '18:00'))
        self.assertEqual([e['name'] for e in lists[1]['entries']], ['Ana'])

    def test_same_activity_two_hours_remains_two_lists(self):
        a = build_activity_message('Yoga', datetime(2026, 11, 14, 9), 2).replace('1.', '1. Ana', 1)
        b = build_activity_message('Yoga', datetime(2026, 11, 14, 18), 2).replace('1.', '1. Juan', 1)
        result = parse_lists(a + '\n\n' + b)
        self.assertEqual([g['time'] for g in result], ['09:00', '18:00'])

    def test_unknown_activity_is_preserved_for_manual_review(self):
        result = parse_lists('Actividad: Baile\nFecha: 13/11/2026\nHora: 18:00\n1. Ana')
        self.assertEqual(result[0]['activity'], 'Baile')
        self.assertEqual(result[0]['kind'], 'activity')

    def test_legacy_blocks_are_still_openbox(self):
        result = parse_lists('Lista 13/11/2026\nBloque A\n1. Juan', {'08:00': 'A'}, {'A'})
        self.assertEqual(result[0]['kind'], 'open_box')

    def test_missing_headers_do_not_guess_a_class(self):
        result = parse_lists('1. Juan\n2. Ana')
        self.assertIsNone(result[0]['activity'])
        self.assertIsNone(result[0]['date'])

    def test_invalid_date_does_not_crash(self):
        result = parse_lists('Actividad: Spinning\n31 de febrero\n1. Ana')
        self.assertIsNone(result[0]['date'])

    def test_empty_generated_list_has_no_names(self):
        self.assertEqual(parse_lists(build_activity_message('Spinning', datetime(2026, 11, 13, 18), 3)), [])

    def test_weekly_schedule_uses_local_time_across_dst(self):
        rows = weekly_sessions('spin', date(2026, 8, 30), datetime.min.time().replace(hour=18), 3, 12, 60)
        self.assertEqual(len(rows), 3)
        self.assertTrue(all('18:00:00' in row['starts_at'] for row in rows))
        self.assertNotEqual(rows[0]['starts_at'][-6:], rows[-1]['starts_at'][-6:])


class CapacityTests(unittest.TestCase):
    def test_capacity_changes_only_the_selected_date_session(self):
        db = FakeDB()
        saved, error = save_session_capacities(db, 'open_box', db.rows['block_sessions'], {'open-session': 8})
        self.assertIsNone(error)
        self.assertEqual(saved, ['open-session'])
        self.assertEqual(db.rows['block_sessions'][0]['capacity'], 8)
        self.assertEqual(db.rows['blocks'][0]['capacity'], 3)

    def test_cannot_reduce_below_existing_enrollments(self):
        db = FakeDB()
        db.rows['enrollments'] = [dict(block_session_id='open-session', status='enrolled') for _ in range(2)]
        saved, error = save_session_capacities(db, 'open_box', db.rows['block_sessions'], {'open-session': 1})
        self.assertEqual(saved, [])
        self.assertIsNotNone(error)
        self.assertEqual(db.rows['block_sessions'][0]['capacity'], 3)

    def test_does_not_overwrite_another_admin_capacity_change(self):
        db = FakeDB()
        stale = [{**db.rows['block_sessions'][0], 'capacity': 2}]
        saved, error = save_session_capacities(db, 'open_box', stale, {'open-session': 8})
        self.assertEqual(saved, [])
        self.assertIsNotNone(error)
        self.assertEqual(db.rows['block_sessions'][0]['capacity'], 3)


class DaySessionTests(unittest.TestCase):
    def test_missing_blocks_are_created_and_reservations_fill_their_spot(self):
        from lib.registration_ui import ensure_day_sessions, enrolled_names
        from tests.memory_db import DB
        day = date(2026, 12, 14)
        blocks = [dict(id='bA', name='A', start_time='08:00:00', end_time='09:30:00', capacity=3, teacher_id=None, weekdays=[1], active=True),
                  dict(id='bB', name='B', start_time='10:00:00', end_time='11:00:00', capacity=3, teacher_id=None, weekdays=[1], active=True)]
        db = DB(dict(block_sessions=[dict(id='sA', block_id='bA', session_date=str(day), capacity=3, status='scheduled',
                                          blocks=dict(name='A', start_time='08:00:00', end_time='09:30:00', active=True))],
                     enrollments=[dict(block_session_id='sA', student_id='juan', status='enrolled', created_at='2026-12-12T15:00:00+00:00', students=dict(full_name='Juan Pérez')),
                                  dict(block_session_id='sA', student_id='ana', status='enrolled', created_at='2026-12-12T15:04:05.123456+00:00', students=dict(full_name='Ana López')),
                                  dict(block_session_id='old', student_id='ana', status='cancelled', cancelled_at='2026-12-12T12:04:05.123456-03:00', created_at='2026-12-01T10:00:00+00:00')]))
        ensure_day_sessions(db, day, blocks)
        self.assertEqual(sorted(s['block_id'] for s in db.rows['block_sessions']), ['bA', 'bB'])
        taken = enrolled_names(db, ['sA'])
        message = build_message(day, [dict(blocks[0], taken=taken['sA']), blocks[1]])
        self.assertIn('*Bloque A* (08:00 - 09:30)\n1. Juan Pérez\n2. Ana López (Recuperada)\n3.', message)
        names = [e['name'] for e in parse_lists(message, {'08:00': 'A', '10:00': 'B'}, {'A', 'B'}, day)[0]['entries']]
        self.assertEqual(names, ['Juan Pérez', 'Ana López'])
        self.assertIn('*Bloque B* (10:00 - 11:00)\n1.\n2.\n3.', message)


class ScreenTests(unittest.TestCase):
    def setUp(self):
        self.db = FakeDB()
        self.patches = [patch('lib.auth.db', return_value=self.db), patch('lib.auth.is_admin', return_value=True),
                        patch('lib.auth.current_profile', return_value={'id': 'admin', 'role': 'admin'})]
        for item in self.patches:
            item.start()
        self.app = AppTest.from_file(str(ROOT / 'views/inscripciones.py'))
        self.app.session_state['registration_section'] = 'Pegar listas'

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()

    def analyze(self, text):
        self.app.text_area[0].input(text)
        next(b for b in self.app.button if b.label == 'Analizar listas').click().run()

    def test_page_opens_in_create_message(self):
        app = AppTest.from_file(str(ROOT / 'views/inscripciones.py')).run()
        self.assertEqual(app.segmented_control(key='registration_section').value, 'Crear mensaje')

    def test_draft_waits_for_explicit_analyze_button(self):
        self.app.run()
        self.app.text_area[0].input('1. Juan').run()
        self.assertEqual(self.db.queries, [])
        self.assertFalse(any(b.label == 'Confirmar inscripciones' for b in self.app.button))

    def test_empty_import_does_not_execute_hidden_sections(self):
        self.app.run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.db.queries, [])
        self.assertEqual(len(self.app.text_area), 1)

    def test_message_section_renders_without_a_pasted_list(self):
        self.app.run()
        self.app.session_state['registration_section'] = 'Crear mensaje'
        self.app.run()
        self.assertFalse(self.app.exception)
        self.assertEqual(len(self.app.code), 1)
        self.assertIn('Actividad: *OpenBox*', self.app.code[0].value)
        self.assertNotIn('students', self.db.queries)

    def test_editing_capacity_updates_the_message(self):
        self.app.run()
        self.app.session_state['registration_section'] = 'Crear mensaje'
        self.app.run()
        self.app.number_input[0].set_value(8)
        next(b for b in self.app.button if b.label == 'Actualizar cupos y mensaje').click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.db.rows['block_sessions'][0]['capacity'], 8)
        self.assertIn('8.', self.app.code[0].value)
        self.assertNotIn('9.', self.app.code[0].value)

    def test_mixed_import_detects_both_classes(self):
        self.app.run()
        text = build_message(today_cl(), BLOCKS).replace('1.', '1. Juan', 1)
        text += '\n\n' + build_activity_message('Spinning', datetime.combine(today_cl(), datetime.min.time()).replace(hour=18), 3).replace('1.', '1. Ana', 1)
        self.analyze(text)
        self.assertFalse(self.app.exception, [e.message for e in self.app.exception])
        confirm = next(b for b in self.app.button if b.label == 'Confirmar inscripciones')
        self.assertFalse(confirm.disabled)
        confirm.click().run()
        self.assertFalse(self.app.exception)
        entries = self.db.imports[0]['p_entries']
        self.assertEqual([(e['kind'], e['student_id'], e['session_id']) for e in entries],
                         [('open_box', 'juan', 'open-session'), ('activity', 'ana', 'spin-session')])

    def test_inscritos_loads_without_any_pasted_text(self):
        self.app.run()
        self.app.session_state['registration_section'] = 'Inscritos'
        self.app.run()
        self.assertFalse(self.app.exception)
        self.assertEqual(len(self.app.text_area), 0)
        self.assertIn('block_sessions', self.db.queries)

    def test_activity_roster_is_separate_from_openbox(self):
        self.app.run()
        self.app.session_state['registration_section'] = 'Inscritos'
        self.app.session_state['roster_activity'] = 'spinning'
        self.app.run()
        self.assertFalse(self.app.exception)
        self.assertIn('activity_sessions', self.db.queries)
        self.assertNotIn('block_sessions', self.db.queries)

    def test_roster_lists_activities_by_name_and_filters_the_selected_one(self):
        self.db.rows['activities'].append({'id': 'yoga', 'name': 'Yoga'})
        self.db.rows['activity_sessions'].append({**self.db.rows['activity_sessions'][0], 'id': 'yoga-session', 'activity_id': 'yoga', 'activities': {'name': 'Yoga'}})
        self.app.session_state['registration_section'] = 'Inscritos'
        self.app.session_state['roster_activity'] = 'spinning'
        self.app.run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.app.selectbox(key='roster_activity').options, ['OpenBox', 'Spinning', 'Yoga'])
        self.assertTrue(any('Spinning' in exp.label for exp in self.app.expander))
        self.assertFalse(any('Yoga' in exp.label for exp in self.app.expander))
        self.app.selectbox(key='roster_activity').select('yoga').run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any('Yoga' in exp.label for exp in self.app.expander))
        self.assertFalse(any('Spinning' in exp.label for exp in self.app.expander))

    def test_missing_hour_requires_a_class_choice(self):
        self.app.run()
        self.analyze(f'Actividad: Spinning\nFecha: {today_cl():%d/%m/%Y}\n1. Ana')
        confirm = next(b for b in self.app.button if b.label == 'Confirmar inscripciones')
        self.assertTrue(confirm.disabled)

    def test_review_and_roster_show_classes_left(self):
        today = str(today_cl())
        self.db.rows['student_plans'] = [
            {'id': 'p1', 'student_id': 'juan', 'status': 'active', 'starts_on': today, 'expires_on': today, 'open_box_total': 12, 'open_box_used': 7},
            {'id': 'p2', 'student_id': 'ana', 'status': 'active', 'starts_on': today, 'expires_on': today, 'open_box_total': None, 'open_box_used': 3}]
        self.app.run()
        self.analyze(build_message(today_cl(), BLOCKS).replace('1.', '1. Juan', 1).replace('2.', '2. Ana', 1))
        self.assertFalse(self.app.exception)
        text = ' '.join(m.value for m in self.app.markdown)
        self.assertIn('Le quedan 5 clases', text)
        self.assertIn('<span class="reg-plan-n">5/12</span>', text)
        self.assertIn('usadas: 7', text)
        self.assertIn('Clases ilimitadas', text)
        self.assertNotIn('con plan vencido', text)
        self.db.rows['enrollments'] = [{'id': 'e1', 'block_session_id': 'open-session', 'student_id': 'juan', 'status': 'enrolled',
                                        'source': 'whatsapp', 'refunded': False, 'students': STUDENTS[0]}]
        self.db.rows['block_sessions'][0]['session_date'] = today
        self.app.session_state['registration_section'] = 'Inscritos'
        self.app.run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any('Le quedan 5 clases' in c.value for c in self.app.caption))

    def test_summary_counts_expired_plans(self):
        self.db.rows['student_plans'] = [{'id': 'p1', 'student_id': 'juan', 'status': 'active', 'starts_on': '2026-01-01',
                                          'expires_on': '2026-01-31', 'open_box_total': 12, 'open_box_used': 12}]
        self.app.run()
        self.analyze(build_message(today_cl(), BLOCKS).replace('1.', '1. Juan', 1))
        self.assertFalse(self.app.exception)
        text = ' '.join(m.value for m in self.app.markdown)
        self.assertIn('con plan vencido o sin plan', text)
        self.assertIn('Plan vencido', text)

    def test_existing_and_repeated_names_are_not_imported_again(self):
        self.db.rows['enrollments'] = [{'block_session_id': 'open-session', 'student_id': 'juan', 'status': 'enrolled'}]
        text = build_message(today_cl(), BLOCKS).replace('1.', '1. Juan', 1).replace('2.', '2. Ana', 1).replace('3.', '3. Ana', 1)
        self.app.run()
        self.analyze(text)
        self.assertFalse(self.app.exception)
        next(b for b in self.app.button if b.label == 'Confirmar inscripciones').click().run()
        self.assertEqual([e['student_id'] for e in self.db.imports[0]['p_entries']], ['ana'])

    def test_pending_people_are_first_and_recognized_rows_are_collapsed(self):
        self.app.run()
        self.analyze(build_message(today_cl(), BLOCKS).replace('1.', '1. Juan', 1).replace('2.', '2. Zacarías Soto', 1).replace('3.', '3. Ana', 1))
        self.assertFalse(self.app.exception)
        keys = [node.key for node in self.app.main if getattr(node, 'key', None) and str(node.key).startswith('registration_person_')]
        self.assertEqual(keys[0], 'registration_person_0_1')
        html = ' '.join(m.value for m in self.app.markdown)
        self.assertIn('Identifica a quién corresponde cada nombre · 1', html)
        self.assertIn('Revisa la lista de cada clase', html)
        self.assertIn('2/3 cupos ocupados · 2 nuevas', html)

    def test_selection_survives_moving_to_recognized_section(self):
        self.app.run()
        self.analyze(build_message(today_cl(), BLOCKS).replace('1.', '1. Zacarías Soto', 1))
        selector = next(widget for widget in self.app.selectbox if str(widget.key).endswith('_0_person'))
        selector.select('ana').run()
        self.assertFalse(self.app.exception)
        self.assertEqual(next(widget for widget in self.app.selectbox if str(widget.key).endswith('_0_person')).value, 'ana')
        self.app.run()
        self.assertEqual(next(widget for widget in self.app.selectbox if str(widget.key).endswith('_0_person')).value, 'ana')
        html = ' '.join(m.value for m in self.app.markdown)
        self.assertNotIn('Identifica a quién corresponde', html)
        self.assertIn('Ana López</strong><span class="reg-pill reg-pill-new">Nueva</span>', html)

    def test_discard_is_separate_from_student_selection_and_does_not_cancel_saved_bookings(self):
        day, b = self.two_block_day()
        previous = {'id': 'previous', 'block_session_id': 'open-session', 'student_id': 'juan', 'status': 'enrolled'}
        self.db.rows['enrollments'] = [previous]
        self.app.run()
        self.analyze(build_message(day, [b]).replace('1.', '1. Juan', 1))
        name = next(widget for widget in self.app.selectbox if str(widget.key).endswith('_0_person'))
        self.assertNotIn('Omitir esta persona', name.options)
        self.assertEqual(name.value, 'juan')
        next(button for button in self.app.button if button.label == 'Descartar esta reserva').click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(previous['status'], 'enrolled')
        self.assertEqual(self.db.imports, [])
        self.assertEqual(next(widget for widget in self.app.selectbox if str(widget.key).endswith('_0_person')).value, 'juan')
        next(button for button in self.app.button if button.label == 'Restaurar en la lista').click().run()
        self.assertEqual(next(widget for widget in self.app.selectbox if str(widget.key).endswith('_0_person')).value, 'juan')
        self.assertFalse(next(button for button in self.app.button if button.label == 'Confirmar inscripciones').disabled)

    def test_previous_reservation_action_targets_the_saved_booking(self):
        from unittest.mock import patch
        day, b = self.two_block_day()
        previous = {'id': 'previous', 'block_session_id': 'open-session', 'student_id': 'juan', 'status': 'enrolled'}
        self.db.rows['enrollments'] = [previous]
        self.app.run()
        self.analyze(build_message(day, [b]).replace('1.', '1. Juan', 1))
        with patch('lib.registration_actions.dlg_cancelar') as cancel:
            next(button for button in self.app.button if button.label == 'Cancelar reserva anterior').click().run()
            self.assertEqual(cancel.call_args.args[0]['id'], 'previous')
            self.assertEqual(cancel.call_args.args[1]['id'], 'open-session')
        self.assertEqual(previous['status'], 'enrolled')

    def test_calendar_override_changes_only_this_reservation(self):
        day, b = self.two_block_day()
        original = build_message(day, [BLOCKS[0]]).replace('1.', '1. Juan', 1)
        self.app.run()
        self.analyze(original)
        selector = next(widget for widget in self.app.selectbox if str(widget.key).endswith('_0_person'))
        key = str(selector.key)[:-len('_person')]
        new_day = day + timedelta(days=1)
        destination = dict(id='future-b', session_date=str(new_day), capacity=3, blocks=b)
        self.db.rows['block_sessions'].append(destination)
        self.app.session_state[key + '_reservation_override'] = {'day': new_day, 'session_id': 'future-b'}
        self.app.run()
        self.assertFalse(self.app.exception)
        next(button for button in self.app.button if button.label == 'Confirmar inscripciones').click().run()
        self.assertEqual(self.db.imports[0]['p_entries'][0]['session_id'], 'future-b')
        self.assertEqual(self.db.imports[0]['p_entries'][0]['student_id'], 'juan')

    def two_block_day(self):
        from copy import deepcopy
        self.db.rows = deepcopy(self.db.rows)
        day = today_cl() + timedelta(days=1)
        b = {**BLOCKS[0], 'id': 'block-b', 'name': 'B', 'start_time': '09:30', 'end_time': '11:00'}
        self.db.rows['blocks'].append(b)
        self.db.rows['block_sessions'] = [
            {'id': 'open-session', 'session_date': str(day), 'capacity': 3, 'blocks': BLOCKS[0]},
            {'id': 'open-b', 'session_date': str(day), 'capacity': 3, 'blocks': b}]
        return day, b

    def test_warns_when_same_student_appears_in_two_blocks(self):
        day, b = self.two_block_day()
        text = build_message(day, [BLOCKS[0], b]).replace('1.', '1. Juan')
        self.app.run()
        self.analyze(text)
        self.assertFalse(self.app.exception)
        self.assertTrue(any('más de un bloque' in warning.value for warning in self.app.warning))
        for row_key in ['registration_person_0_0', 'registration_person_0_1']:
            row = self.app.main.get_by_key(row_key)
            self.assertTrue(any('más de un bloque' in warning.value for warning in row.get('warning')))
        self.assertFalse(next(b for b in self.app.button if b.label == 'Confirmar inscripciones').disabled)

    def test_second_paste_checks_the_previous_reservation(self):
        day, b = self.two_block_day()
        self.db.rows['enrollments'] = [{'block_session_id': 'open-session', 'student_id': 'juan', 'status': 'enrolled'}]
        self.app.run()
        self.analyze(build_message(day, [b]).replace('1.', '1. Juan', 1))
        self.assertFalse(self.app.exception)
        self.assertTrue(any('más de un bloque' in warning.value and 'Bloque A' in warning.value and 'Bloque B' in warning.value for warning in self.app.warning))

    def test_repeated_paste_warns_even_when_no_new_reservations_remain(self):
        day, b = self.two_block_day()
        self.db.rows['enrollments'] = [
            {'block_session_id': 'open-session', 'student_id': 'juan', 'status': 'enrolled'},
            {'block_session_id': 'open-b', 'student_id': 'juan', 'status': 'enrolled'}]
        self.app.run()
        self.analyze(build_message(day, [b]).replace('1.', '1. Juan', 1))
        self.assertFalse(self.app.exception)
        self.assertTrue(any('más de un bloque' in warning.value for warning in self.app.warning))

    def test_over_capacity_disables_confirmation(self):
        self.db.rows['block_sessions'][0] = {**self.db.rows['block_sessions'][0], 'capacity': 1}
        text = build_message(today_cl(), BLOCKS).replace('1.', '1. Juan', 1).replace('2.', '2. Ana', 1)
        self.app.run()
        self.analyze(text)
        self.assertTrue(next(b for b in self.app.button if b.label == 'Confirmar inscripciones').disabled)


if __name__ == '__main__':
    unittest.main()
