from flask import Flask, render_template, request, jsonify, session, send_file, redirect, url_for, abort
from flask_login import login_required, current_user
import uuid
import os
import json as _json
import io
import hashlib
from datetime import datetime
from functools import wraps
from config import Config
from database.models import DatabaseManager, db
from embeddings.processor import DocumentProcessor
from rag.retriever import DocumentRetriever
from rag.generator import ResponseGenerator
from law_generator import LawProjectGenerator, DataValidator
from law_generator.generator import LawProjectData
from law_generator.export import DocumentExporter
from legal_analytics import LegalCommentAnalyzer, AnalyticsDashboard, DataLoader
from contracts import ContractGenerator, ContractAnalyzer, ContractTemplates
from contracts.storage import ContractStorage
from contracts.structurer import ContractStructurer
from contracts.lifecycle import ContractLifecycle, InvalidTransition, LockedForSigning

# Инициализация Flask приложения
app = Flask(__name__)
app.config.from_object(Config)

# Инициализация компонентов RAG системы
db_manager = DatabaseManager()
db_manager.init_app(app)

# Flask-Login
from flask_login import LoginManager
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'auth.login'
login_manager.login_message = 'Войдите, чтобы продолжить'


@login_manager.user_loader
def load_user(user_id):
    from database.models import User
    return User.query.get(int(user_id))


# Глобальные переменные для ленивой загрузки RAG
doc_processor = None
retriever = None
rag_initialized = False
rag_initializing = False

# Инициализация генераторов с поддержкой провайдеров
generator = None
law_generator = None

try:
    from llm_providers.factory import LLMProviderFactory
    provider = LLMProviderFactory.get_current_provider()
    if provider:
        generator = ResponseGenerator(provider=provider)
        law_generator = LawProjectGenerator(provider=provider, database_manager=db_manager)
        print(f"✅ LLM провайдер инициализирован: {Config.LLM_PROVIDER_TYPE}")
        
        # Проверяем доступность провайдера
        if not provider.is_available():
            print(f"⚠️  ВНИМАНИЕ: Ollama недоступна!")
            print("   Убедитесь, что Ollama запущена: ollama serve")
            print("   Или установите модель: ollama pull gpt-oss:20b")
    else:
        print("⚠️  ВНИМАНИЕ: LLM провайдер не настроен!")
        print("   Убедитесь, что Ollama запущена на http://localhost:11434")
        print("   Установите модель: ollama pull gpt-oss:20b")
        print("   Установите LLM_PROVIDER_TYPE=ollama в .env")
except Exception as e:
    print(f"⚠️  Ошибка инициализации LLM провайдера: {e}")
    print("   Проверьте настройки в config.py или переменные окружения")

# Инициализация модуля договоров
contract_templates = ContractTemplates()
contract_storage = ContractStorage()
_lifecycle = ContractLifecycle()

from contracts.signature_verifier import SignatureVerifier
from contracts.blockchain import BlockchainAnchor

_sig_verifier = SignatureVerifier(
    root_cert_path=os.path.join(app.root_path, 'static', 'certs', 'nuc_rk_root.cer')
)

blockchain_anchor = BlockchainAnchor.from_env()
if blockchain_anchor:
    print(f'⛓  Blockchain anchor ready on {blockchain_anchor.chain_name}')
else:
    print('ℹ  Blockchain anchor disabled (set BLOCKCHAIN_RPC_URL, BLOCKCHAIN_PRIVATE_KEY, CONTRACT_ANCHOR_ADDRESS to enable)')


def _derive_signers_from_parties(parties):
    if not parties:
        return []
    out = []
    for p in parties:
        role = p.get('role')
        iin = p.get('iin_bin') or p.get('iin') or p.get('bin')
        name = p.get('name')
        if role and iin and name:
            out.append({'role': role, 'iin_bin': iin, 'name': name, 'status': 'pending'})
    return out


contract_generator = None
contract_analyzer = None
contract_structurer = None
try:
    if provider:
        contract_generator = ContractGenerator(provider=provider)
        contract_analyzer = ContractAnalyzer(provider=provider)
        contract_structurer = ContractStructurer(provider=provider)
        print("✅ Модуль договоров инициализирован")
except Exception as e:
    print(f"⚠️  Ошибка инициализации модуля договоров: {e}")

# Инициализация валидатора данных и экспортера
data_validator = DataValidator()
document_exporter = DocumentExporter()

# Инициализация компонентов правовой аналитики
legal_analyzer = LegalCommentAnalyzer()
analytics_dashboard = AnalyticsDashboard()
data_loader = DataLoader()

_PAGE_PATHS = {'/', '/chat', '/chat-simple', '/tools', '/about', '/law-generator', '/legal-analytics'}

@app.before_request
def track_visit():
    """Запись посещений публичных страниц"""
    if request.method != 'GET':
        return
    if request.path not in _PAGE_PATHS:
        return
    try:
        ip = request.headers.get('CF-Connecting-IP') or \
             request.headers.get('X-Forwarded-For', request.remote_addr).split(',')[0].strip()
        ip_hash = hashlib.sha256(ip.encode()).hexdigest()
        ua = request.headers.get('User-Agent', '')
        referer = request.headers.get('Referer', '')
        # Определяем тип устройства
        ua_lower = ua.lower()
        if any(k in ua_lower for k in ('mobile', 'android', 'iphone')):
            device = 'mobile'
        elif any(k in ua_lower for k in ('tablet', 'ipad')):
            device = 'tablet'
        else:
            device = 'desktop'
        db_manager.record_visit(request.path, ip_hash, ua, referer or None, device)
    except Exception:
        pass


def initialize_rag_system():
    """Инициализация системы поиска по документам по требованию"""
    global doc_processor, retriever, rag_initialized, rag_initializing
    
    if rag_initialized or rag_initializing:
        return True
    
    try:
        rag_initializing = True
        print("🔄 Инициализация ИИ системы поиска по документам...")
        
        with app.app_context():
            doc_processor = DocumentProcessor(db_manager)
            retriever = DocumentRetriever(db_manager)
        
        rag_initialized = True
        rag_initializing = False
        # Expose to blueprint via app context
        app.doc_processor = doc_processor
        app.retriever = retriever
        print("✅ ИИ система успешно инициализирована")
        return True

    except Exception as e:
        rag_initializing = False
        print(f"❌ Ошибка инициализации ИИ системы: {e}")
        return False

def ensure_rag_initialized():
    """Проверка и инициализация системы поиска по документам если необходимо"""
    if not rag_initialized:
        return initialize_rag_system()
    return True


# Регистрация blueprints (после определения всех shared функций)
from blueprints.admin import admin_bp
app.register_blueprint(admin_bp)

from blueprints.auth import auth_bp
app.register_blueprint(auth_bp)

# Expose shared objects to blueprint via current_app
app.db_manager = db_manager
app.doc_processor = doc_processor  # None until RAG initialized; updated in initialize_rag_system
app.retriever = retriever           # None until RAG initialized; updated in initialize_rag_system
app.generator = generator
app.ensure_rag_initialized = ensure_rag_initialized


@app.route('/')
def index():
    """Главная страница - дашборд с инструментами"""
    return render_template('index.html')

@app.route('/chat')
def chat_page():
    """Страница чата с поиском по документам"""
    # Создаем новую сессию если её нет
    if 'session_id' not in session:
        session['session_id'] = str(uuid.uuid4())
    
    # Получаем статистику базы данных
    stats = db_manager.get_documents_stats()
    
    return render_template('chat.html', stats=stats, use_rag=True)

@app.route('/chat-simple')
def chat_simple_page():
    """Страница простого чата без поиска по документам"""
    # Создаем новую сессию если её нет
    if 'session_id' not in session:
        session['session_id'] = str(uuid.uuid4())
    
    return render_template('chat_simple.html', use_rag=False)

@app.route('/tools')
def tools_page():
    """Страница инструментов"""
    return render_template('tools.html')

@app.route('/about')
def about_page():
    """Страница о платформе"""
    return render_template('about.html')

@app.route('/api/chat/upload', methods=['POST'])
def chat_upload():
    """Загрузка PDF или DOCX файла для анализа в чате"""
    if 'file' not in request.files:
        return jsonify({'error': 'Файл не прикреплён'}), 400

    file = request.files['file']
    if not file.filename:
        return jsonify({'error': 'Пустое имя файла'}), 400

    filename = file.filename.lower()
    extracted_text = ''

    try:
        if filename.endswith('.pdf'):
            import pdfplumber
            import tempfile, os
            with tempfile.NamedTemporaryFile(delete=False, suffix='.pdf') as tmp:
                file.save(tmp.name)
                tmp_path = tmp.name
            try:
                with pdfplumber.open(tmp_path) as pdf:
                    pages = []
                    for page in pdf.pages[:30]:  # max 30 страниц
                        text = page.extract_text()
                        if text:
                            pages.append(text)
                    extracted_text = '\n\n'.join(pages)
            finally:
                os.unlink(tmp_path)

        elif filename.endswith('.docx'):
            from docx import Document
            import tempfile, os
            with tempfile.NamedTemporaryFile(delete=False, suffix='.docx') as tmp:
                file.save(tmp.name)
                tmp_path = tmp.name
            try:
                doc = Document(tmp_path)
                paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
                extracted_text = '\n'.join(paragraphs)
            finally:
                os.unlink(tmp_path)

        else:
            return jsonify({'error': 'Поддерживаются только PDF и DOCX файлы'}), 400

        if not extracted_text.strip():
            return jsonify({'error': 'Не удалось извлечь текст из документа'}), 400

        # Ограничиваем длину до ~8000 символов
        if len(extracted_text) > 8000:
            extracted_text = extracted_text[:8000] + '\n\n[...текст обрезан, показаны первые 8000 символов]'

        return jsonify({
            'success': True,
            'text': extracted_text,
            'filename': file.filename,
            'length': len(extracted_text)
        })

    except Exception as e:
        return jsonify({'error': f'Ошибка при чтении файла: {str(e)}'}), 500


@app.route('/api/chat', methods=['POST'])
def chat():
    """API для обработки чат-запросов"""
    try:
        data = request.get_json()
        user_query = data.get('query', '').strip()
        use_rag = data.get('use_rag', True)  # По умолчанию используем поиск по документам
        
        if not user_query:
            return jsonify({
                'error': 'Пустой запрос',
                'answer': 'Пожалуйста, введите ваш вопрос.'
            }), 400
        
        if not generator:
            error_msg = """⚠️ **LLM провайдер не настроен**

**Решения для локальной работы:**
1. Убедитесь, что Ollama запущена (`ollama serve`)
2. Установите модель: `ollama pull gpt-oss:20b`
3. Настройте в `/admin` → Настройки моделей LLM

**Быстрый старт:**
```bash
ollama serve
ollama pull gpt-oss:20b
```"""
            return jsonify({
                'error': 'LLM провайдер не настроен',
                'answer': error_msg,
                'error_type': 'config_error'
            }), 500
        
        # Получаем ID сессии
        session_id = session.get('session_id', str(uuid.uuid4()))
        session['session_id'] = session_id
        
        # Если режим поиска по документам включен, проверяем инициализацию
        if use_rag:
            # Проверяем инициализацию системы поиска по документам
            if not ensure_rag_initialized():
                error_msg = """⚠️ **ИИ система не инициализирована**

Пожалуйста, сначала инициализируйте систему:
1. Перейдите в `/admin`
2. Нажмите "Инициализировать систему поиска" или "Автоматическая настройка"
3. Дождитесь завершения обработки документов

Или переключитесь в режим "Простой чат" для общения без поиска по документам."""
                return jsonify({
                    'error': 'ИИ система не инициализирована',
                    'answer': error_msg,
                    'error_type': 'rag_not_initialized'
                }), 503
            
            # Проверяем наличие документов с embeddings
            stats = db_manager.get_documents_stats()
            if stats.get('chunks_with_embeddings', 0) == 0:
                error_msg = """⚠️ **Документы не обработаны**

Документы загружены, но embeddings еще не созданы.

**Решения:**
1. Перейдите в `/admin`
2. Нажмите "Обработать все документы" для создания embeddings
3. Или используйте "Автоматическая настройка"
4. Или переключитесь в режим "Чистый чат" для общения без поиска по документам

После обработки документов чат будет работать."""
                return jsonify({
                    'error': 'Документы не обработаны',
                    'answer': error_msg,
                    'error_type': 'no_embeddings',
                    'stats': stats
                }), 503
            
            # Поиск релевантных документов
            try:
                search_results = retriever.hybrid_search(user_query, Config.TOP_K_RESULTS)
                formatted_results = retriever.format_search_results(search_results)
            except Exception as e:
                print(f"Ошибка при поиске документов: {e}")
                error_msg = f"Ошибка при поиске документов: {str(e)}"
                return jsonify({
                    'error': error_msg,
                    'answer': error_msg,
                    'error_type': 'search_error'
                }), 500
        else:
            # Режим без поиска по документам - не ищем документы
            formatted_results = []
        
        # Получаем историю разговора
        conversation_history = db_manager.get_chat_history(session_id, limit=5)
        
        # Генерируем ответ
        try:
            if use_rag:
                response_data = generator.generate_response(
                    user_query, 
                    formatted_results, 
                    conversation_history
                )
            else:
                # Режим без поиска по документам - используем основной провайдер (Ollama)
                if not generator:
                    raise Exception("LLM провайдер не настроен")
                response_data = generator.generate_response_without_rag(
                    user_query,
                    conversation_history
                )
                response_data['model_type'] = 'ollama'
        except Exception as e:
            print(f"Ошибка при генерации ответа: {e}")
            error_msg = f"Ошибка при генерации ответа: {str(e)}"
            return jsonify({
                'error': error_msg,
                'answer': error_msg,
                'error_type': 'generation_error',
                'sources': formatted_results,
                'search_results_count': len(formatted_results)
            }), 500
        
        # Сохраняем в историю только если нет критической ошибки
        chat_history_id = None
        if not response_data.get('error_type') == 'api_error':
            try:
                chat_history_id = db_manager.save_chat_history(
                    session_id,
                    user_query,
                    response_data['answer'],
                    response_data['sources']
                )
            except Exception as e:
                print(f"Ошибка сохранения истории: {e}")

        return jsonify({
            'answer': response_data['answer'],
            'sources': response_data['sources'],
            'confidence': response_data['confidence'],
            'query_validation': generator.validate_legal_query(user_query) if generator else None,
            'search_results_count': len(formatted_results),
            'session_id': session_id,
            'chat_history_id': chat_history_id,
            'error': response_data.get('error'),
            'error_type': response_data.get('error_type'),
            'model_type': response_data.get('model_type', 'default')
        })
        
    except Exception as e:
        import traceback
        print(f"Ошибка в чате: {e}")
        traceback.print_exc()
        return jsonify({
            'error': f'Произошла ошибка: {str(e)}',
            'answer': f'⚠️ Произошла неожиданная ошибка: {str(e)}\n\nПожалуйста, проверьте логи сервера или обратитесь к администратору.',
            'error_type': 'unexpected_error'
        }), 500

@app.route('/api/search', methods=['POST'])
def search_documents():
    """API для поиска документов без генерации ответа"""
    try:
        data = request.get_json()
        query = data.get('query', '').strip()
        
        if not query:
            return jsonify({'error': 'Пустой запрос'}), 400
        
        # Проверяем инициализацию системы поиска по документам
        if not ensure_rag_initialized():
            return jsonify({
                'error': 'ИИ система не инициализирована. Пожалуйста, сначала инициализируйте систему.'
            }), 503
        
        # Поиск документов
        search_results = retriever.hybrid_search(query, top_k=10)
        formatted_results = retriever.format_search_results(search_results)
        
        return jsonify({
            'results': formatted_results,
            'total_found': len(formatted_results),
            'query': query
        })
        
    except Exception as e:
        print(f"Ошибка поиска: {e}")
        return jsonify({'error': f'Произошла ошибка: {str(e)}'}), 500

@app.route('/api/document/<int:chunk_id>')
def get_document_chunk(chunk_id):
    """Получение подробной информации о чанке документа"""
    try:
        chunk = db_manager.get_chunk_by_id(chunk_id)
        if not chunk:
            return jsonify({'error': 'Чанк не найден'}), 404
        
        # Проверяем инициализацию системы поиска по документам
        if not ensure_rag_initialized():
            return jsonify({
                'error': 'ИИ система не инициализирована. Пожалуйста, сначала инициализируйте систему.'
            }), 503
        
        # Получаем контекст (соседние чанки)
        context = retriever.get_document_context(chunk_id, context_size=2)
        
        return jsonify({
            'chunk': chunk,
            'context': context
        })
        
    except Exception as e:
        print(f"Ошибка получения чанка: {e}")
        return jsonify({'error': f'Произошла ошибка: {str(e)}'}), 500

@app.route('/api/history')
def chat_history():
    """Получение истории чата для текущей сессии"""
    try:
        session_id = session.get('session_id')
        if not session_id:
            return jsonify({'history': []})
        
        history = db_manager.get_chat_history(session_id, limit=20)
        return jsonify({'history': history})
        
    except Exception as e:
        print(f"Ошибка получения истории: {e}")
        return jsonify({'error': f'Произошла ошибка: {str(e)}'}), 500

@app.route('/api/stats')
def get_stats():
    """Получение статистики системы"""
    try:
        stats = db_manager.get_documents_stats()
        return jsonify(stats)
        
    except Exception as e:
        print(f"Ошибка получения статистики: {e}")
        return jsonify({'error': f'Произошла ошибка: {str(e)}'}), 500

@app.route('/api/rag/initialize', methods=['POST'])
def initialize_rag():
    """Инициализация системы поиска по документам"""
    global rag_initialized, rag_initializing
    
    try:
        if rag_initialized:
            return jsonify({
                'success': True,
                'message': 'ИИ система уже инициализирована',
                'initialized': True
            })
        
        if rag_initializing:
            return jsonify({
                'success': False,
                'message': 'ИИ система уже инициализируется',
                'initializing': True
            }), 202
        
        # Инициализируем систему поиска по документам
        success = initialize_rag_system()
        
        if success:
            return jsonify({
                'success': True,
                'message': 'ИИ система успешно инициализирована',
                'initialized': True
            })
        else:
            return jsonify({
                'success': False,
                'message': 'Ошибка инициализации ИИ системы',
                'initialized': False
            }), 500
            
    except Exception as e:
        print(f"Ошибка инициализации системы поиска: {e}")
        return jsonify({
            'success': False,
            'message': f'Произошла ошибка: {str(e)}',
            'initialized': False
        }), 500

@app.route('/api/rag/status')
def rag_status():
    """Получение статуса системы поиска по документам"""
    return jsonify({
        'initialized': rag_initialized,
        'initializing': rag_initializing,
        'ready': rag_initialized and not rag_initializing
    })

# Маршруты для генерации законопроектов

@app.route('/law-generator')
def law_generator_page():
    """Страница генератора законопроектов"""
    if not law_generator:
        return render_template('error.html', 
                             error="LLM провайдер не настроен. Настройте Ollama в /admin"), 500
    
    # Получаем вопросы для сбора данных
    questions = law_generator.get_data_collection_questions()
    
    # Получаем статистику законопроектов
    law_stats = db_manager.get_law_projects_stats()
    
    return render_template('law_generator.html', 
                         questions=questions, 
                         law_stats=law_stats)

@app.route('/api/law-generator/validate', methods=['POST'])
def validate_law_data():
    """Валидация данных для генерации законопроекта"""
    try:
        data = request.get_json()
        
        # Создаем объект данных
        law_data = LawProjectData(**data)
        
        # Валидируем данные
        validation_result = data_validator.validate_project_data(law_data)
        
        return jsonify(validation_result)
        
    except Exception as e:
        return jsonify({
            'is_valid': False,
            'error': f'Ошибка валидации: {str(e)}'
        }), 400

@app.route('/api/law-generator/generate', methods=['POST'])
def generate_law_project():
    """Генерация полного законопроекта"""
    try:
        if not law_generator:
            return jsonify({
                'success': False,
                'error': 'Генератор законопроектов не доступен'
            }), 500
        
        data = request.get_json()
        
        # Создаем объект данных
        law_data = LawProjectData(**data)
        
        # Генерируем полный документ
        generation_result = law_generator.generate_full_document(law_data)
        
        if generation_result['success']:
            # Сохраняем в базу данных
            db_manager.save_law_project(
                generation_result['project_id'],
                data,
                generation_result['sections'],
                generation_result['metadata']
            )
        
        return jsonify(generation_result)
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'Ошибка генерации: {str(e)}'
        }), 500

@app.route('/api/law-generator/session', methods=['POST', 'PUT'])
def manage_generation_session():
    """Управление сессией генерации"""
    try:
        if request.method == 'POST':
            # Создание новой сессии
            session_id = str(uuid.uuid4())
            data = request.get_json() or {}
            
            success = db_manager.save_generation_session(
                session_id,
                current_step=data.get('current_step', 1),
                collected_data=data.get('collected_data', {}),
                validation_results=data.get('validation_results', {})
            )
            
            if success:
                return jsonify({
                    'success': True,
                    'session_id': session_id
                })
            else:
                return jsonify({
                    'success': False,
                    'error': 'Ошибка создания сессии'
                }), 500
                
        elif request.method == 'PUT':
            # Обновление существующей сессии
            data = request.get_json()
            session_id = data.get('session_id')
            
            if not session_id:
                return jsonify({
                    'success': False,
                    'error': 'Отсутствует session_id'
                }), 400
            
            success = db_manager.save_generation_session(
                session_id,
                current_step=data.get('current_step'),
                collected_data=data.get('collected_data'),
                validation_results=data.get('validation_results')
            )
            
            return jsonify({'success': success})
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'Ошибка управления сессией: {str(e)}'
        }), 500

@app.route('/api/law-generator/session/<session_id>')
def get_generation_session(session_id):
    """Получение данных сессии генерации"""
    try:
        session_data = db_manager.get_generation_session(session_id)
        
        if session_data:
            return jsonify({
                'success': True,
                'session': session_data
            })
        else:
            return jsonify({
                'success': False,
                'error': 'Сессия не найдена'
            }), 404
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'Ошибка получения сессии: {str(e)}'
        }), 500

@app.route('/api/law-projects')
def get_law_projects():
    """Получение списка законопроектов"""
    try:
        status = request.args.get('status')
        limit = int(request.args.get('limit', 50))
        
        projects = db_manager.get_law_projects_list(status=status, limit=limit)
        law_stats = db_manager.get_law_projects_stats()
        
        return jsonify({
            'success': True,
            'projects': projects,
            'stats': law_stats
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'Ошибка получения списка: {str(e)}'
        }), 500

@app.route('/api/law-projects/<project_id>')
def get_law_project(project_id):
    """Получение конкретного законопроекта"""
    try:
        project = db_manager.get_law_project(project_id)
        
        if project:
            return jsonify({
                'success': True,
                'project': project
            })
        else:
            return jsonify({
                'success': False,
                'error': 'Проект не найден'
            }), 404
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'Ошибка получения проекта: {str(e)}'
        }), 500

@app.route('/api/law-projects/<project_id>/export')
def export_law_project(project_id):
    """Экспорт законопроекта в различных форматах"""
    try:
        project = db_manager.get_law_project(project_id)
        
        if not project:
            return jsonify({
                'success': False,
                'error': 'Проект не найден'
            }), 404
        
        # Получаем формат из параметров запроса
        format_type = request.args.get('format', 'txt')
        
        # Экспортируем проект
        export_result = document_exporter.export_project(project, format_type)
        
        if export_result['success']:
            # Определяем MIME тип
            mime_types = {
                'txt': 'text/plain',
                'json': 'application/json',
                'html': 'text/html',
                'pdf': 'application/pdf'
            }
            
            # Возвращаем файл для скачивания
            return send_file(
                export_result['file_path'],
                as_attachment=True,
                download_name=export_result['filename'],
                mimetype=mime_types.get(format_type, 'application/octet-stream')
            )
        else:
            return jsonify(export_result), 400
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'Ошибка экспорта: {str(e)}'
        }), 500

@app.route('/api/law-projects/<project_id>/export/formats')
def get_export_formats(project_id):
    """Получение списка доступных форматов экспорта"""
    try:
        project = db_manager.get_law_project(project_id)
        
        if not project:
            return jsonify({
                'success': False,
                'error': 'Проект не найден'
            }), 404
        
        formats = document_exporter.get_supported_formats()
        
        return jsonify({
            'success': True,
            'formats': formats,
            'project_id': project_id
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'Ошибка получения форматов: {str(e)}'
        }), 500

@app.route('/api/law-generator/help/<field_name>')
def get_field_help(field_name):
    """Получение справки по полю"""
    try:
        help_info = data_validator.get_validation_help(field_name)
        return jsonify({
            'success': True,
            'help': help_info
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'Ошибка получения справки: {str(e)}'
        }), 500

# Маршруты для правовой аналитики

@app.route('/analytics-showcase')
def analytics_showcase():
    return render_template('analytics_showcase.html')


@app.route('/legal-analytics')
def legal_analytics_page():
    """Страница правовой аналитики"""
    return render_template('legal_analytics.html')

@app.route('/api/legal-analytics/upload', methods=['POST'])
def upload_analytics_data():
    """Загрузка данных для анализа"""
    try:
        if 'file' not in request.files:
            return jsonify({
                'success': False,
                'error': 'Файл не загружен'
            }), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({
                'success': False,
                'error': 'Файл не выбран'
            }), 400
        
        # Сохраняем временный файл
        import tempfile
        import os
        
        with tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx') as tmp_file:
            file.save(tmp_file.name)
            temp_path = tmp_file.name
        
        try:
            # Загружаем данные из Excel
            projects = data_loader.load_from_excel(temp_path)
            
            if not projects:
                return jsonify({
                    'success': False,
                    'error': 'Не удалось загрузить данные из файла'
                }), 400
            
            # Анализируем данные
            analysis_results = legal_analyzer.analyze_projects(projects)
            
            # Генерируем дашборд
            dashboard_data = analytics_dashboard.generate_dashboard_data(analysis_results)
            
            # Конвертируем кортежи в сериализуемый формат
            serializable_data = convert_tuples_to_serializable(dashboard_data)
            
            return jsonify({
                'success': True,
                'message': f'Анализ завершен. Обработано {len(projects)} проектов',
                'dashboard_data': serializable_data,
                'projects_count': len(projects)
            })
            
        finally:
            # Удаляем временный файл
            if os.path.exists(temp_path):
                os.unlink(temp_path)
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'Ошибка обработки файла: {str(e)}'
        }), 500

def convert_tuples_to_serializable(obj):
    """Конвертирует кортежи и другие несериализуемые объекты в сериализуемые"""
    if isinstance(obj, tuple):
        return list(obj)
    elif isinstance(obj, dict):
        return {k: convert_tuples_to_serializable(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [convert_tuples_to_serializable(item) for item in obj]
    else:
        return obj

@app.route('/api/legal-analytics/demo')
def get_demo_analytics():
    """Получение демо-аналитики"""
    try:
        # Загружаем демо-данные
        projects = data_loader.load_demo_data()
        
        # Анализируем данные
        analysis_results = legal_analyzer.analyze_projects(projects)
        
        # Генерируем дашборд
        dashboard_data = analytics_dashboard.generate_dashboard_data(analysis_results)
        
        # Конвертируем кортежи в сериализуемый формат
        serializable_data = convert_tuples_to_serializable(dashboard_data)
        
        return jsonify({
            'success': True,
            'message': 'Демо-аналитика загружена',
            'dashboard_data': serializable_data,
            'projects_count': len(projects)
        })
        
    except Exception as e:
        print(f"Ошибка загрузки демо-данных: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': f'Ошибка загрузки демо-данных: {str(e)}'
        }), 500

@app.route('/api/legal-analytics/export/<format_type>')
def export_analytics_report(format_type):
    """Экспорт отчета аналитики"""
    try:
        # Загружаем демо-данные для экспорта
        projects = data_loader.load_demo_data()
        analysis_results = legal_analyzer.analyze_projects(projects)
        dashboard_data = analytics_dashboard.generate_dashboard_data(analysis_results)
        
        # Экспортируем в нужном формате
        if format_type == 'html':
            content = analytics_dashboard.export_dashboard_data(dashboard_data, 'html')
            
            # Создаем временный файл
            import tempfile
            with tempfile.NamedTemporaryFile(mode='w', suffix='.html', delete=False, encoding='utf-8') as f:
                f.write(content)
                temp_path = f.name
            
            return send_file(
                temp_path,
                as_attachment=True,
                download_name=f'legal_analytics_report_{datetime.now().strftime("%Y%m%d")}.html',
                mimetype='text/html'
            )
        
        elif format_type == 'json':
            content = analytics_dashboard.export_dashboard_data(dashboard_data, 'json')
            
            import tempfile
            with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
                f.write(content)
                temp_path = f.name
            
            return send_file(
                temp_path,
                as_attachment=True,
                download_name=f'legal_analytics_report_{datetime.now().strftime("%Y%m%d")}.json',
                mimetype='application/json'
            )
        
        elif format_type == 'pdf':
            # Добавим поддержку PDF экспорта
            content = analytics_dashboard.export_dashboard_data(dashboard_data, 'pdf')
            
            import tempfile
            with tempfile.NamedTemporaryFile(mode='wb', suffix='.pdf', delete=False) as f:
                f.write(content)
                temp_path = f.name
            
            return send_file(
                temp_path,
                as_attachment=True,
                download_name=f'legal_analytics_report_{datetime.now().strftime("%Y%m%d")}.pdf',
                mimetype='application/pdf'
            )
        
        else:
            return jsonify({
                'success': False,
                'error': 'Неподдерживаемый формат экспорта'
            }), 400
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'Ошибка экспорта: {str(e)}'
        }), 500

@app.route('/api/legal-analytics/advanced-metrics')
def get_advanced_metrics():
    """Получение расширенных метрик аналитики"""
    try:
        # Загружаем демо-данные
        projects = data_loader.load_demo_data()
        
        # Анализируем проекты
        analysis_results = legal_analyzer.analyze_projects(projects)
        
        # Возвращаем только расширенные метрики
        advanced_metrics = {
            'emotion_analysis': analysis_results.get('emotion_analysis', {}),
            'temporal_analysis': analysis_results.get('temporal_analysis', {}),
            'geographic_analysis': analysis_results.get('geographic_analysis', {}),
            'network_analysis': analysis_results.get('network_analysis', {}),
            'controversy_analysis': analysis_results.get('controversy_analysis', {}),
            'quality_metrics': analysis_results.get('quality_metrics', {}),
            'predictive_insights': analysis_results.get('predictive_insights', {})
        }
        
        # Конвертируем кортежи в сериализуемый формат
        serializable_metrics = convert_tuples_to_serializable(advanced_metrics)
        
        return jsonify({
            'success': True,
            'data': serializable_metrics
        })
        
    except Exception as e:
        print(f"Ошибка получения расширенных метрик: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/legal-analytics/ml-insights')
def get_ml_insights():
    """Получение ML-инсайтов и предсказаний"""
    try:
        # Создаем ML-инсайты
        ml_insights = {
            'sentiment_prediction': {
                'next_week': 'Ожидается рост позитивных комментариев на 8%',
                'confidence': 82,
                'trend': 'positive'
            },
            'engagement_prediction': {
                'next_week': 'Прогнозируется увеличение активности на 12%',
                'confidence': 75,
                'trend': 'growing'
            },
            'topic_trends': {
                'emerging': ['AI регулирование', 'Защита данных'],
                'declining': ['Бумажный документооборот'],
                'stable': ['Государственные услуги']
            },
            'risk_alerts': [
                {
                    'type': 'high_controversy',
                    'message': 'Проект 15567336 показывает высокий уровень спорности',
                    'severity': 'high',
                    'recommendation': 'Требуется дополнительное разъяснение позиции'
                }
            ],
            'quality_recommendations': [
                'Увеличить время ответа на комментарии',
                'Привлечь больше экспертов к обсуждению',
                'Создать FAQ по часто задаваемым вопросам'
            ]
        }
        
        return jsonify({
            'success': True,
            'data': ml_insights
        })
        
    except Exception as e:
        print(f"Ошибка получения ML-инсайтов: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

# ==================== Договоры ====================

@app.route('/contracts')
@login_required
def contracts_page():
    types = contract_templates.get_all_types()
    count = contract_storage.count_for_user(user_id=current_user.id)
    from database.models import Contract
    from sqlalchemy import func
    rows = (db.session.query(Contract.status, func.count(Contract.id))
            .filter(Contract.user_id == current_user.id)
            .group_by(Contract.status).all())
    tiles = {r[0]: r[1] for r in rows}
    return render_template(
        'contracts_dashboard.html',
        contract_types=types, contracts_count=count, tiles=tiles,
    )


@app.route('/contracts/new')
@login_required
def contracts_new():
    types = contract_templates.get_all_types()
    return render_template('contracts_new.html', contract_types=types)


@app.route('/contracts/analyze')
@login_required
def contracts_analyze_page():
    types = contract_templates.get_all_types()
    return render_template('contracts_analyze.html', contract_types=types)


@app.route('/contracts/<int:contract_id>')
@login_required
def contracts_workspace(contract_id):
    c = contract_storage.get_for_user(contract_id, user_id=current_user.id)
    if not c:
        abort(404)
    type_info = None
    try:
        type_info = contract_templates.get_type_info(c.contract_type)
    except Exception:
        type_info = None
    explorer_url = os.getenv('BLOCKCHAIN_EXPLORER_URL', '')
    return render_template('contracts_workspace.html', contract=c, type_info=type_info, explorer_url=explorer_url)


@app.route('/verify')
def verify_page():
    return render_template('verify.html')


@app.route('/api/verify', methods=['POST'])
def api_verify():
    import hashlib as _hashlib
    h = None
    if 'file' in request.files:
        f = request.files['file']
        h = _hashlib.sha256(f.read()).hexdigest()
    else:
        data = request.get_json() or {}
        h = (data.get('hash') or '').strip().lower()
    if not h or len(h) != 64 or not all(ch in '0123456789abcdef' for ch in h):
        return jsonify({'success': False, 'error': 'Нужен sha256 hash (64 hex) или файл'}), 400
    if BLOCKCHAIN_STUB:
        from database.models import Contract as _Contract
        from datetime import datetime as _dt
        c = _Contract.query.filter_by(signed_hash=h).first()
        if c and c.blockchain_tx:
            ts = int(_dt.fromisoformat(c.blockchain_tx['anchored_at']).timestamp()) \
                if c.blockchain_tx.get('anchored_at') else 0
            return jsonify({
                'success': True, 'anchored': True, 'hash': h,
                'timestamp': ts,
                'signature_count': c.blockchain_tx.get('signature_count', 0),
                'chain': c.blockchain_tx.get('chain', 'demo-stub'),
                'contract_address': c.blockchain_tx.get('contract_address', ''),
                'tx_hash': c.blockchain_tx.get('tx_hash', ''),
            })
        return jsonify({'success': True, 'anchored': False, 'hash': h,
                        'chain': 'demo-stub', 'reason': 'Hash не найден в базе демо-цепочки'}), 200
    if not blockchain_anchor:
        return jsonify({
            'success': True, 'anchored': False, 'hash': h,
            'reason': 'Блокчейн-сервис недоступен на этом сервере',
        }), 200
    try:
        result = blockchain_anchor.verify(h)
    except Exception as e:
        return jsonify({'success': False, 'error': f'Ошибка блокчейна: {e}'}), 500
    return jsonify({
        'success': True, 'anchored': result['exists'], 'hash': h,
        'timestamp': result['timestamp'],
        'signature_count': result['signature_count'],
        'chain': blockchain_anchor.chain_name,
        'contract_address': blockchain_anchor.contract.address,
    })

@app.route('/api/contracts/types')
@login_required
def get_contract_types():
    """Список типов договоров"""
    return jsonify({'success': True, 'types': contract_templates.get_all_types()})

@app.route('/api/contracts/fields/<contract_type>')
@login_required
def get_contract_fields(contract_type):
    """Поля формы для типа договора"""
    fields = contract_templates.get_fields(contract_type)
    if not fields:
        return jsonify({'success': False, 'error': 'Неизвестный тип договора'}), 404
    sections = contract_templates.get_sections(contract_type)
    type_info = contract_templates.get_type_info(contract_type)
    return jsonify({'success': True, 'fields': fields, 'sections': sections, 'type_info': type_info})

@app.route('/api/contracts/generate', methods=['POST'])
@login_required
def generate_contract():
    """Генерация договора"""
    if not contract_generator:
        return jsonify({'success': False, 'error': 'Генератор договоров не инициализирован'}), 503
    data = request.get_json() or {}
    contract_type = data.pop('contract_type', None)
    language = data.pop('language', 'ru')
    if not contract_type:
        return jsonify({'success': False, 'error': 'Не указан тип договора'}), 400
    if rag_initialized and retriever:
        contract_generator.retriever = retriever
    result = contract_generator.generate(contract_type, data, language)
    if result.get('success'):
        pa = data.get('party_a_name'); pb = data.get('party_b_name')
        title = f"{pa} — {pb}" if (pa and pb) else None
        saved = contract_storage.save_generated(
            user_id=current_user.id, contract_type=contract_type,
            text=result.get('contract_text', ''), language=language, title=title,
        )
        result['contract_id'] = saved.id
    return jsonify(result)

@app.route('/api/contracts/analyze', methods=['POST'])
@login_required
def analyze_contract():
    """Анализ договора"""
    if not contract_analyzer:
        return jsonify({'success': False, 'error': 'Анализатор договоров не инициализирован'}), 503
    text = ''
    contract_type = None
    if 'file' in request.files:
        file = request.files['file']
        if file.filename:
            text = contract_analyzer.extract_text_from_file(file)
            contract_type = request.form.get('contract_type')
    else:
        data = request.get_json() or {}
        text = data.get('text', '')
        contract_type = data.get('contract_type')
    if not text or len(text.strip()) < 50:
        return jsonify({'success': False, 'error': 'Текст договора слишком короткий или не удалось извлечь текст из файла'}), 400
    if rag_initialized and retriever:
        contract_analyzer.retriever = retriever
    result = contract_analyzer.analyze(text, contract_type)
    if result.get('success'):
        detected_type = None
        if isinstance(result.get('analysis'), dict):
            detected_type = result['analysis'].get('contract_type_detected')
        saved = contract_storage.save_uploaded(
            user_id=current_user.id, text=text,
            contract_type=contract_type or detected_type,
            analysis=result.get('analysis'),
        )
        result['contract_id'] = saved.id
    return jsonify(result)

@app.route('/api/contracts/my')
@login_required
def my_contracts():
    """Список договоров текущего пользователя"""
    ct = request.args.get('type') or None
    status = request.args.get('status') or None
    limit = min(int(request.args.get('limit', 50)), 100)
    offset = int(request.args.get('offset', 0))
    items = contract_storage.list_for_user(
        user_id=current_user.id, contract_type=ct, status=status,
        limit=limit, offset=offset,
    )
    total = contract_storage.count_for_user(user_id=current_user.id)
    return jsonify({
        'success': True,
        'contracts': [c.to_dict(include_text=False) for c in items],
        'total': total,
    })


@app.route('/api/contracts/<int:contract_id>')
@login_required
def get_contract(contract_id):
    """Получить договор по ID"""
    c = contract_storage.get_for_user(contract_id, user_id=current_user.id)
    if not c:
        return jsonify({'success': False, 'error': 'Не найден'}), 404
    return jsonify({'success': True, 'contract': c.to_dict()})


@app.route('/api/contracts/<int:contract_id>', methods=['PATCH'])
@login_required
def update_contract(contract_id):
    """Обновить договор"""
    c = contract_storage.get_for_user(contract_id, user_id=current_user.id)
    if not c:
        return jsonify({'success': False, 'error': 'Не найден'}), 404
    data = request.get_json() or {}
    if 'text' in data and (c.status or 'draft') != 'draft':
        return jsonify({'success': False, 'error': 'Текст заблокирован — договор в процессе подписания'}), 409
    updated = contract_storage.update(contract_id, user_id=current_user.id, **data)
    return jsonify({'success': True, 'contract': updated.to_dict()})


@app.route('/api/contracts/<int:contract_id>', methods=['DELETE'])
@login_required
def delete_contract(contract_id):
    """Удалить договор"""
    ok = contract_storage.delete(contract_id, user_id=current_user.id)
    if not ok:
        return jsonify({'success': False, 'error': 'Не найден'}), 404
    return jsonify({'success': True})


@app.route('/api/contracts/<int:contract_id>/lock-for-signing', methods=['POST'])
@login_required
def api_lock_for_signing(contract_id):
    c = contract_storage.get_for_user(contract_id, user_id=current_user.id)
    if not c:
        return jsonify({'success': False, 'error': 'Не найден'}), 404
    data = request.get_json() or {}
    signers = data.get('required_signers') or _derive_signers_from_parties(c.parties)
    if not signers:
        return jsonify({'success': False, 'error': 'Не удалось определить подписантов. Добавьте в parties поля role, name, iin_bin.'}), 400
    try:
        _lifecycle.lock_for_signing(c, required_signers=signers)
        db.session.commit()
    except InvalidTransition as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    return jsonify({'success': True, 'contract': c.to_dict()})


@app.route('/api/contracts/<int:contract_id>/cancel-signing', methods=['POST'])
@login_required
def api_cancel_signing(contract_id):
    c = contract_storage.get_for_user(contract_id, user_id=current_user.id)
    if not c:
        return jsonify({'success': False, 'error': 'Не найден'}), 404
    try:
        _lifecycle.cancel_signing(c)
        db.session.commit()
    except InvalidTransition as e:
        return jsonify({'success': False, 'error': str(e)}), 409
    return jsonify({'success': True, 'contract': c.to_dict()})


@app.route('/api/contracts/<int:contract_id>/signatures', methods=['POST'])
@login_required
def api_add_signature(contract_id):
    c = contract_storage.get_for_user(contract_id, user_id=current_user.id)
    if not c:
        return jsonify({'success': False, 'error': 'Не найден'}), 404
    data = request.get_json() or {}
    party_role = data.get('party_role')
    pkcs7_b64 = data.get('pkcs7_b64')
    if not party_role or not pkcs7_b64:
        return jsonify({'success': False, 'error': 'party_role и pkcs7_b64 обязательны'}), 400
    if not c.signed_hash:
        return jsonify({'success': False, 'error': 'Договор не зафиксирован для подписания'}), 400

    try:
        payload = bytes.fromhex(c.signed_hash)
    except ValueError:
        return jsonify({'success': False, 'error': 'Некорректный signed_hash'}), 500

    info = _sig_verifier.verify(pkcs7_b64, expected_data=payload)
    if not info['valid']:
        return jsonify({'success': False, 'error': '; '.join(info['issues']) or 'Подпись не прошла проверку'}), 400

    signers = c.required_signers or []
    match = next((s for s in signers if s.get('role') == party_role), None)
    if not match:
        return jsonify({'success': False, 'error': f'Роль {party_role} не в списке подписантов'}), 400
    if match.get('iin_bin') and info.get('iin') and match['iin_bin'] != info['iin']:
        return jsonify({'success': False, 'error': 'ИИН сертификата не совпадает с ожидаемым подписантом'}), 400

    from datetime import datetime as _dt
    envelope = {
        'party_role': party_role,
        'signer_iin': info['iin'],
        'signer_name': info['name'],
        'cert_serial': info['cert_serial'],
        'pkcs7_b64': pkcs7_b64,
        'signed_at': _dt.utcnow().isoformat(),
        'ocsp_status': info['ocsp_status'],
    }
    try:
        _lifecycle.record_signature(c, party_role=party_role, envelope=envelope)
        db.session.commit()
    except InvalidTransition as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    return jsonify({'success': True, 'contract': c.to_dict()})


BLOCKCHAIN_STUB = os.getenv('BLOCKCHAIN_STUB') == '1'


def _stub_anchor(doc_hash_hex: str, signer_iins: list, sig_count: int) -> dict:
    """Fake blockchain anchor for demo — no actual chain."""
    import hashlib
    from datetime import datetime as _dt
    fake_tx = '0x' + hashlib.sha256(f'{doc_hash_hex}|{_dt.utcnow().isoformat()}'.encode()).hexdigest()
    fake_block = int(_dt.utcnow().timestamp()) % 10_000_000
    return {
        'chain': 'demo-stub',
        'tx_hash': fake_tx,
        'block_number': fake_block,
        'contract_address': '0x0000000000000000000000000000000000000000',
        'signers_hash_hex': hashlib.sha256('|'.join(sorted(signer_iins)).encode()).hexdigest(),
        'signature_count': sig_count,
        'anchored_at': _dt.utcnow().isoformat(),
        'stub': True,
    }


@app.route('/api/contracts/<int:contract_id>/anchor', methods=['POST'])
@login_required
def api_anchor(contract_id):
    if not blockchain_anchor and not BLOCKCHAIN_STUB:
        return jsonify({'success': False, 'error': 'Блокчейн-сервис не настроен'}), 503
    c = contract_storage.get_for_user(contract_id, user_id=current_user.id)
    if not c:
        return jsonify({'success': False, 'error': 'Не найден'}), 404
    if c.status != 'signed':
        return jsonify({'success': False, 'error': 'Договор должен быть подписан всеми сторонами'}), 400
    if c.blockchain_tx:
        return jsonify({'success': False, 'error': 'Уже зафиксирован в блокчейне'}), 400
    try:
        signer_iins = [e.get('signer_iin') for e in (c.pkcs7_envelopes or []) if e.get('signer_iin')]
        if BLOCKCHAIN_STUB:
            tx = _stub_anchor(c.signed_hash, signer_iins, len(signer_iins))
        else:
            import base64
            envelopes = c.pkcs7_envelopes or []
            envelope_bytes = b''.join(base64.b64decode(e['pkcs7_b64']) for e in envelopes if e.get('pkcs7_b64'))
            tx = blockchain_anchor.anchor(
                doc_hash_hex=c.signed_hash,
                signer_iins=signer_iins,
                sig_count=len(signer_iins),
                pkcs7_envelope_bytes=envelope_bytes,
            )
        _lifecycle.record_anchor(c, tx=tx)
        db.session.commit()
    except Exception as e:
        return jsonify({'success': False, 'error': f'Ошибка блокчейна: {e}'}), 500
    return jsonify({'success': True, 'contract': c.to_dict()})


@app.route('/api/contracts/<int:contract_id>/structure', methods=['POST'])
@login_required
def structure_contract(contract_id):
    if not contract_structurer:
        return jsonify({'success': False, 'error': 'Структуратор не инициализирован'}), 503
    c = contract_storage.get_for_user(contract_id, user_id=current_user.id)
    if not c:
        return jsonify({'success': False, 'error': 'Не найден'}), 404
    result = contract_structurer.structure(c.text or '')
    if result.get('success'):
        data = result['data']
        contract_storage.update(
            contract_id, user_id=current_user.id,
            parties=data.get('parties'),
            obligations=data.get('obligations'),
            financial_terms=data.get('financial_terms'),
        )
        refreshed = contract_storage.get_for_user(contract_id, user_id=current_user.id)
        result['contract'] = refreshed.to_dict()
    return jsonify(result)

def _markdown_to_docx(md_text: str, title: str = 'Договор'):
    """Parse markdown into a formatted DOCX. Handles h1-h3, bold, italic, ul/ol, paragraphs, hr."""
    import markdown as md_lib
    from docx import Document
    from docx.shared import Pt, Cm
    from html.parser import HTMLParser
    from io import BytesIO

    html = md_lib.markdown(md_text, extensions=['extra', 'sane_lists'])

    doc = Document()
    for section in doc.sections:
        section.left_margin = Cm(2); section.right_margin = Cm(2)
        section.top_margin = Cm(2); section.bottom_margin = Cm(2)
    style = doc.styles['Normal']
    style.font.name = 'Times New Roman'
    style.font.size = Pt(12)

    class DocxBuilder(HTMLParser):
        def __init__(self, doc):
            super().__init__()
            self.doc = doc
            self.current = None
            self.style_stack = []
            self.list_stack = []
        def handle_starttag(self, tag, attrs):
            if tag in ('h1', 'h2', 'h3'):
                level = int(tag[1])
                self.current = self.doc.add_paragraph()
                self.current.style = self.doc.styles[f'Heading {level}']
            elif tag == 'p':
                self.current = self.doc.add_paragraph()
            elif tag in ('ul', 'ol'):
                self.list_stack.append('bullet' if tag == 'ul' else 'number')
            elif tag == 'li':
                style_name = 'List Bullet' if self.list_stack and self.list_stack[-1] == 'bullet' else 'List Number'
                try:
                    self.current = self.doc.add_paragraph(style=style_name)
                except KeyError:
                    self.current = self.doc.add_paragraph()
            elif tag == 'hr':
                p = self.doc.add_paragraph()
                p.add_run('_' * 60)
                self.current = None
            elif tag in ('strong', 'b'):
                self.style_stack.append('bold')
            elif tag in ('em', 'i'):
                self.style_stack.append('italic')
            elif tag == 'br':
                if self.current is not None:
                    self.current.add_run().add_break()
        def handle_endtag(self, tag):
            if tag in ('p', 'h1', 'h2', 'h3', 'li'):
                self.current = None
            elif tag in ('ul', 'ol'):
                if self.list_stack: self.list_stack.pop()
            elif tag in ('strong', 'b', 'em', 'i'):
                if self.style_stack: self.style_stack.pop()
        def handle_data(self, data):
            if not data:
                return
            if self.current is None:
                if data.strip():
                    self.current = self.doc.add_paragraph()
                else:
                    return
            run = self.current.add_run(data)
            if 'bold' in self.style_stack: run.bold = True
            if 'italic' in self.style_stack: run.italic = True

    DocxBuilder(doc).feed(html)
    buf = BytesIO()
    doc.save(buf); buf.seek(0)
    return buf


def _markdown_to_pdf(md_text: str, title: str = 'Договор'):
    """Parse markdown into HTML + render to PDF via xhtml2pdf."""
    import markdown as md_lib
    from xhtml2pdf import pisa
    from io import BytesIO

    html_body = md_lib.markdown(md_text, extensions=['extra', 'sane_lists', 'tables'])
    html = f"""<!doctype html><html><head><meta charset="utf-8"><style>
        @page {{ size: A4; margin: 2cm; }}
        body {{ font-family: 'Times New Roman', Georgia, serif; font-size: 11pt; line-height: 1.55; color: #1a1a1a; }}
        h1 {{ font-size: 18pt; text-align: center; font-weight: bold; margin: 0 0 18pt; }}
        h2 {{ font-size: 14pt; font-weight: bold; margin: 14pt 0 6pt; border-bottom: 1px solid #cbd5e1; padding-bottom: 2pt; }}
        h3 {{ font-size: 12pt; font-weight: bold; margin: 10pt 0 5pt; }}
        p {{ text-align: justify; margin: 0 0 8pt; }}
        ul, ol {{ margin: 0 0 8pt 18pt; }}
        li {{ margin-bottom: 3pt; }}
        strong {{ font-weight: bold; }}
        em {{ font-style: italic; }}
        hr {{ border: none; border-top: 1px solid #cbd5e1; margin: 14pt 0; }}
        table {{ width: 100%; border-collapse: collapse; margin: 10pt 0; font-size: 10pt; }}
        th, td {{ border: 1px solid #94a3b8; padding: 4pt 6pt; text-align: left; }}
        th {{ background: #f1f5f9; font-weight: bold; }}
        blockquote {{ border-left: 2pt solid #4f6ef7; padding-left: 8pt; color: #475569; font-style: italic; }}
    </style></head><body>{html_body}</body></html>"""
    buf = BytesIO()
    pisa.CreatePDF(src=html, dest=buf, encoding='utf-8')
    buf.seek(0)
    return buf


@app.route('/api/contracts/<int:contract_id>/export')
@login_required
def export_contract(contract_id):
    """Экспорт договора в DOCX или PDF"""
    fmt = request.args.get('fmt', 'docx')
    c = contract_storage.get_for_user(contract_id, user_id=current_user.id)
    if not c:
        return jsonify({'success': False, 'error': 'Не найден'}), 404
    text = c.text or ''
    from io import BytesIO
    if fmt == 'docx':
        buf = _markdown_to_docx(text, title=c.title or 'Договор')
        return send_file(buf, as_attachment=True,
                         download_name=f'contract_{contract_id}.docx',
                         mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
    if fmt == 'pdf':
        buf = _markdown_to_pdf(text, title=c.title or 'Договор')
        return send_file(buf, as_attachment=True,
                         download_name=f'contract_{contract_id}.pdf',
                         mimetype='application/pdf')
    return jsonify({'success': False, 'error': 'Неподдерживаемый формат'}), 400


@app.errorhandler(404)
def not_found(error):
    return render_template('404.html'), 404

@app.errorhandler(500)
def internal_error(error):
    return render_template('500.html'), 500

# Инициализация при запуске
def initialize_app():
    """Инициализация приложения"""
    print("🚀 Запуск LawVision — юридическая платформа")
    print("=" * 60)
    
    # Проверяем наличие документов
    if os.path.exists(Config.DOCUMENTS_DIR):
        doc_count = len([f for f in os.listdir(Config.DOCUMENTS_DIR) if f.endswith('.txt')])
        print(f"📁 Найдено {doc_count} документов в {Config.DOCUMENTS_DIR}")
    else:
        print(f"⚠️  Директория с документами {Config.DOCUMENTS_DIR} не найдена")
    
    # Проверяем базу данных (в контексте приложения)
    with app.app_context():
        stats = db_manager.get_documents_stats()
        print(f"🗄️  База данных: {stats['documents_count']} документов, {stats['chunks_count']} чанков")
        print(f"🧠 Embeddings: {stats['chunks_with_embeddings']} чанков ({stats['embedding_progress']:.1f}%)")
        
        # Автоматическая инициализация RAG системы
        if stats['chunks_with_embeddings'] > 0:
            print("\n🔄 Автоматическая инициализация ИИ системы...")
            initialize_rag_system()
        elif stats['documents_count'] > 0 and stats['chunks_count'] == 0:
            print("\n🔄 Обработка документов и инициализация ИИ системы...")
            initialize_rag_system()
            if doc_processor:
                result = doc_processor.process_all_documents(Config.DOCUMENTS_DIR)
                if result.get('processed', 0) > 0:
                    print(f"✅ Обработано {result['processed']} документов")

        # Обновляем stats после возможной обработки
        stats = db_manager.get_documents_stats()
        if stats['chunks_with_embeddings'] > 0:
            print(f"\n✅ База данных готова: {stats['documents_count']} документов, {stats['chunks_with_embeddings']} чанков с embeddings")
        elif stats['documents_count'] > 0:
            print("\n⚠️  Embeddings не созданы. Перейдите в /admin для обработки")
    
    # Проверяем статус LLM провайдера
    try:
        from llm_providers.factory import LLMProviderFactory
        provider = LLMProviderFactory.get_current_provider()
        if provider and provider.is_available():
            print(f"\n✅ LLM провайдер настроен: {Config.LLM_PROVIDER_TYPE} ({Config.LLM_MODEL})")
        else:
            print("\n⚠️  ВНИМАНИЕ: LLM провайдер не доступен!")
            print(f"   Тип: {Config.LLM_PROVIDER_TYPE}")
            print(f"   Убедитесь, что Ollama запущена на {Config.OLLAMA_BASE_URL}")
            print("   Запустите: ollama serve")
            print("   Установите модель: ollama pull gpt-oss:20b")
    except Exception as e:
        print(f"\n⚠️  Ошибка проверки LLM провайдера: {e}")
    
    print("=" * 60)
    print("🌐 LawVision готов к работе!")
    print("   Интерфейс: http://localhost:5003")
    print("   Админ панель: http://localhost:5003/admin")
    print("=" * 60)

if __name__ == '__main__':
    initialize_app()
    app.run(host='0.0.0.0', port=5003, debug=Config.DEBUG) 