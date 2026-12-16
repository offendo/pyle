"""Managed evaluation options, import reuse, and evaluator lifetime."""
from concurrent.futures import ThreadPoolExecutor

import pytest

import pyle


def checked(response):
    assert isinstance(response, dict)
    assert not response['error'], response
    assert not any(m['severity'] == 'error' for m in response['messages']), response
    return response


def test_single_batch_and_overrides():
    with pyle.Evaluator(timeout=5000, n_workers=2, return_info_tree=True) as lean:
        response, duration = lean.evaluate('import Init\n#eval 2 + 2')
        assert checked(response)['messages'][-1]['data'] == '4'
        assert response['trees'] is not None
        assert isinstance(duration, int)
        responses, durations = lean.evaluate(
            ('import Init\n#eval 3 + 3', 'import Init\n#eval 4 + 4'),
            timeout=1000, n_workers=1, return_info_tree=False,
        )
        assert [checked(r)['messages'][-1]['data'] for r in responses] == ['6', '8']
        assert all(r['trees'] is None for r in responses)
        assert len(durations) == 2
        response, _ = lean.evaluate('import Init\n#check Nat')
        assert checked(response)['trees'] is not None
        assert lean.evaluate([]) == ([], [])


def test_import_reuse_and_clear(monkeypatch):
    native = pyle.backend.get_backend()
    original = native.evaluate
    incoming_headers = []

    def observe(*args, **kwargs):
        incoming_headers.append(set(kwargs['state_cache']))
        return original(*args, **kwargs)

    monkeypatch.setattr(native, 'evaluate', observe)
    with pyle.Evaluator(cache_size=1) as lean:
        checked(lean.evaluate('import Init\n#check Nat')[0])
        checked(lean.evaluate('import Init\n#check Bool')[0])
        lean.clear_cache()
        checked(lean.evaluate('import Init\n#check Nat')[0])
    with pyle.Evaluator() as other:
        checked(other.evaluate('import Init\n#check Nat')[0])
    assert incoming_headers == [set(), {'import Init'}, set(), set()]


def test_body_declarations_are_not_retained():
    with pyle.Evaluator() as lean:
        checked(lean.evaluate('import Init\ndef pylePrivateValue := 42')[0])
        response, _ = lean.evaluate('import Init\n#check pylePrivateValue')
        assert any(m['severity'] == 'error' for m in response['messages'])
        checked(lean.evaluate('import Init\n#check Nat')[0])


def test_close_and_context_exception():
    lean = pyle.Evaluator()
    with pytest.raises(LookupError):
        with lean:
            raise LookupError('caller failed')
    lean.close()
    for operation in (lambda: lean.evaluate('#check Nat'), lean.clear_cache, lean.__enter__):
        with pytest.raises(RuntimeError, match='closed'):
            operation()


@pytest.mark.parametrize('option, value', [('timeout', -1), ('n_workers', 0), ('cache_size', 0)])
def test_invalid_defaults(option, value):
    with pytest.raises(ValueError, match=option):
        pyle.Evaluator(**{option: value})


@pytest.mark.parametrize('option, value', [('timeout', -1), ('n_workers', 0)])
def test_invalid_override_keeps_evaluator_usable(option, value):
    with pyle.Evaluator() as lean:
        with pytest.raises(ValueError, match=option):
            lean.evaluate([], **{option: value})
        assert lean.evaluate([]) == ([], [])


def test_shared_evaluator_from_python_threads():
    with pyle.Evaluator() as lean, ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lean.evaluate, ['import Init\n#eval 1', 'import Init\n#eval 2']))
        assert [checked(response)['messages'][-1]['data'] for response, _ in results] == ['1', '2']
