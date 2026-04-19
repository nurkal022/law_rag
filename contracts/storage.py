from typing import Optional, List
from database.models import db, Contract


class ContractStorage:
    """CRUD for Contract model. All operations enforce ownership."""

    ALLOWED_UPDATE_FIELDS = {
        'title', 'text', 'parties', 'obligations', 'financial_terms',
        'effective_date', 'expires_at', 'status', 'language',
    }
    ALLOWED_STATUSES = {'draft', 'ready', 'signed', 'active', 'completed', 'cancelled'}

    def save_generated(self, *, user_id: int, contract_type: str, text: str,
                       title: str = None, language: str = 'ru',
                       parties=None, obligations=None, financial_terms=None) -> Contract:
        c = Contract(
            user_id=user_id, contract_type=contract_type, text=text,
            title=title or f'{contract_type} — черновик',
            language=language, source='generated',
            parties=parties, obligations=obligations, financial_terms=financial_terms,
        )
        c.update_hash()
        db.session.add(c); db.session.commit()
        return c

    def save_uploaded(self, *, user_id: int, text: str, contract_type: str = None,
                      analysis: dict = None, title: str = None) -> Contract:
        c = Contract(
            user_id=user_id, contract_type=contract_type or 'other',
            text=text, title=title or 'Загруженный договор',
            source='uploaded', analysis=analysis,
        )
        c.update_hash()
        db.session.add(c); db.session.commit()
        return c

    def get_for_user(self, contract_id: int, *, user_id: int) -> Optional[Contract]:
        return Contract.query.filter_by(id=contract_id, user_id=user_id).first()

    def list_for_user(self, *, user_id: int, contract_type: str = None,
                      status: str = None, limit: int = 50, offset: int = 0) -> List[Contract]:
        q = Contract.query.filter_by(user_id=user_id)
        if contract_type:
            q = q.filter_by(contract_type=contract_type)
        if status:
            q = q.filter_by(status=status)
        return q.order_by(Contract.updated_at.desc()).limit(limit).offset(offset).all()

    def count_for_user(self, *, user_id: int) -> int:
        return Contract.query.filter_by(user_id=user_id).count()

    def update(self, contract_id: int, *, user_id: int, **fields) -> Optional[Contract]:
        c = self.get_for_user(contract_id, user_id=user_id)
        if not c:
            return None
        text_changed = False
        for k, v in fields.items():
            if k not in self.ALLOWED_UPDATE_FIELDS:
                continue
            if k == 'status' and v not in self.ALLOWED_STATUSES:
                continue
            if k == 'text':
                text_changed = c.text != v
            setattr(c, k, v)
        if text_changed:
            c.update_hash()
        db.session.commit()
        return c

    def delete(self, contract_id: int, *, user_id: int) -> bool:
        c = self.get_for_user(contract_id, user_id=user_id)
        if not c:
            return False
        db.session.delete(c); db.session.commit()
        return True
