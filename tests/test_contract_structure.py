from contracts.structurer import ContractStructurer


class _FakeProvider:
    def chat_completion(self, messages, model, temperature, max_tokens):
        return {'content': '{"parties": [{"role": "buyer", "name": "Иванов"}], '
                '"obligations": [{"party": "buyer", "action": "pay", "amount": 100000}], '
                '"financial_terms": {"amount": 100000, "currency": "KZT"}}',
                'model': model}


def test_structurer_parses_json_response():
    s = ContractStructurer(provider=_FakeProvider())
    r = s.structure('ДОГОВОР КУПЛИ-ПРОДАЖИ. ' + 'x' * 200)
    assert r['success']
    assert r['data']['parties'][0]['name'] == 'Иванов'
    assert r['data']['financial_terms']['currency'] == 'KZT'


def test_structurer_handles_markdown_wrapper():
    class P:
        def chat_completion(self, **kwargs):
            return {'content': '```json\n{"parties": [], "obligations": [], "financial_terms": {}}\n```',
                    'model': 'x'}
    s = ContractStructurer(provider=P())
    r = s.structure('x' * 200)
    assert r['success']
    assert r['data']['parties'] == []


def test_structurer_short_text_rejected():
    s = ContractStructurer(provider=_FakeProvider())
    r = s.structure('short')
    assert not r['success']


def test_structurer_no_provider():
    s = ContractStructurer(provider=None)
    r = s.structure('x' * 200)
    assert not r['success']
