import json
from config import Config


class ContractStructurer:
    """Extract structured fields (parties/obligations/financial_terms) from free-text contracts."""

    def __init__(self, provider=None):
        self.provider = provider

    def structure(self, text: str) -> dict:
        if not self.provider:
            return {'success': False, 'error': 'LLM провайдер не настроен'}
        if not text or len(text.strip()) < 100:
            return {'success': False, 'error': 'Текст слишком короткий'}

        analysis_text = text[:8000]
        system_prompt = (
            'Вы — юрист-аналитик. Извлеките из текста договора ключевые структурированные данные. '
            'Верните СТРОГО JSON (без markdown):\n'
            '{\n'
            '  "parties": [{"role": "seller|buyer|lessor|lessee|employer|employee|...", '
            '"name": "...", "iin_bin": "...", "address": "...", "email": "..."}],\n'
            '  "obligations": [{"party": "role", "action": "...", "amount": число или null, '
            '"deadline": "YYYY-MM-DD or null"}],\n'
            '  "financial_terms": {"amount": число, "currency": "KZT|USD|EUR", '
            '"schedule": "upfront|monthly|installments|other", "schedule_details": "..."}\n'
            '}\n'
            'Если поля нет в тексте — используй null или пустую строку.'
        )
        try:
            resp = self.provider.chat_completion(
                messages=[
                    {'role': 'system', 'content': system_prompt},
                    {'role': 'user', 'content': f'Текст договора:\n\n{analysis_text}'},
                ],
                model=Config.LLM_MODEL, temperature=0.1, max_tokens=Config.MAX_TOKENS,
            )
            content = resp.get('content', '')
            if '```json' in content:
                content = content.split('```json')[1].split('```')[0]
            elif '```' in content:
                content = content.split('```')[1].split('```')[0]
            data = json.loads(content.strip())
            return {'success': True, 'data': data}
        except json.JSONDecodeError as e:
            return {'success': False, 'error': f'Не удалось распарсить ответ: {e}'}
        except Exception as e:
            return {'success': False, 'error': str(e)}
