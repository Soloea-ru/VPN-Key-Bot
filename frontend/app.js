const tg = window.Telegram.WebApp;
tg.expand();

// Never take telegram_id from the query string (spoofable) and never default to 1.
const telegramId = tg.initDataUnsafe?.user?.id || null;

const API_URL = window.location.origin;

async function loadUserKeys() {
    if (!telegramId) {
        document.getElementById('keysList').innerHTML = '<div class="loading"> Нет Telegram-сессии </div>';
        return;
    }
    try {
        const responce = await fetch(`${API_URL}/api/user/${telegramId}`);
        const data = await responce.json();
        document.getElementById('activeKeys').textContent = data.active_keys;
        renderKeys(data.keys);
    } catch (error) {
        console.error('Ошибка загрузки ключей:', error);
        document.getElementById('keysList').innerHTML = '<div class="loading"> Ошибка загрузки </div>';
    }
}

async function loadAvailablePorts() {
    try {
        const responce = await fetch(`${API_URL}/api/available-ports`);
        const data = await responce.json();
        document.getElementById('availablePorts').textContent = data.total_available;

    } catch (error) {
        console.error(`Ошибка загрузки портов:`, error);
    }
    
}

function renderKeys(keys) {
    const keysList = document.getElementById('keyList');

    if (!keys || keys.length === 0) {
        keysList.innerHTML = '<div class="loadind"> У вас пока нет ключей </div>';
        return;
    }

    keysList.innerHTML = '';

    keys.forEach(key => {
        const keyCard = document.createElement('div');
        keyCard.className = `key-card ${!key.is_active ? 'expired' : ''}`;
        const expiryDate = new Date(key.expires_at);
        const now = new Data();
        const daysLeft = Math.ceil((expiryDate - now) / (1000 * 60 * 60 * 24));

        keyCard.innerHTML = `
            <div class="key-header">
                <span class="key-port"> Порт: ${key.port}</span>
                <span class="key-status"> ${key.is_active ? (daysLeft > 0 ? ` ${daysLeft}дн.`: 'Истекает') : `Истек`}</span>
            </div>
            <div class="key-details">
                <div> Лимит: ${key.traffic_limit_gb} GB </div>
                <div> Истекает: ${expiryDate.toLocaleDateString('ru-RU')}</div>
            </div>
        `;

        keysList.appendChild(keyCard);
        
    });
}

async function createNewKey() {
    if (!telegramId) {
        tg.showPopup({
            title: 'Ошибка',
            message: 'Нет Telegram-сессии',
            buttons: [{type: 'ok'}]
        });
        return;
    }
    tg.showPopup({
        title: 'Создание ключа',
        message: 'Выберите срок действия:',
        buttons: [
            {id: '30', type: 'default', text: '30 дней'},
            {id: '60', type: 'default', text: '60 дней'},
            {id: '90', type: 'default', text: '90 дней'},
            {id: 'cancel', type: 'cancel', text: 'Отмена'}
        ]
    }, async (buttonId) => {
        if (buttonId === 'cancel') return;
        
        const days = parseInt(buttonId);
        
        tg.showPopup({
            title: 'Подтверждение',
            message: `Создать ключ на ${days} дней?`,
            buttons: [
                {id: 'yes', type: 'default', text: 'Да'},
                {id: 'no', type: 'cancel', text: 'Нет'}
            ]
        }, async (confirm) => {
            if (confirm !== 'yes') return;
            
            tg.showLoading();
            
            try {
                const response = await fetch(`${API_URL}/api/create-key`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({
                        telegram_id: parseInt(telegramId),
                        days: days,
                        traffic_gb: 100
                    })
                });
                
                const result = await response.json();
                tg.hideLoading();
                
                if (result.success) {
                    showKeyModal(result);
                    loadUserKeys();
                    loadAvailablePorts();
                    
                    tg.showPopup({
                        title: 'Успех!',
                        message: 'VPN ключ успешно создан',
                        buttons: [{type: 'ok'}]
                    });
                } else {
                    tg.showPopup({
                        title: 'Ошибка',
                        message: result.message || 'Не удалось создать ключ',
                        buttons: [{type: 'ok'}]
                    });
                }
            } catch (error) {
                tg.hideLoading();
                console.error('Ошибка:', error);
                tg.showPopup({
                    title: 'Ошибка',
                    message: 'Произошла ошибка при создании ключа',
                    buttons: [{type: 'ok'}]
                });
            }
        });
    });
}

function showKeyModal(keyData) {
    const modal = document.getElementById('keyModal');
    document.getElementById('modalPort').textContent = keyData.port;
    document.getElementById('modalExpiry').textContent = new Date(keyData.expires_at).toLocaleDateString('ru-RU');
    document.getElementById('connectionString').value = keyData.connection_string;
    modal.style.display = 'block';
}

function closeModal() {
    document.getElementById('keyModal').style.display = 'none';
}

function copyConnectionString() {
    const textarea = document.getElementById('connectionString');
    textarea.select();
    document.execCommand('copy');
    
    tg.showPopup({
        title: 'Скопировано!',
        message: 'VLESS ссылка скопирована',
        buttons: [{type: 'ok'}]
    });
}

document.addEventListener('DOMContentLoaded', () => {
    loadUserKeys();
    loadAvailablePorts();
    
    document.getElementById('createKeyBtn').onclick = createNewKey;
    
    document.getElementById('refreshBtn').onclick = () => {
        loadUserKeys();
        loadAvailablePorts();
        tg.showPopup({
            title: 'Обновлено',
            message: 'Данные обновлены',
            buttons: [{type: 'ok'}]
        });
    };
});

document.querySelector('.close')?.addEventListener('click', closeModal);

window.onclick = function(event) {
    const modal = document.getElementById('keyModal');
    if (event.target === modal) closeModal();
}