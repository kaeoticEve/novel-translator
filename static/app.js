document.addEventListener('DOMContentLoaded', () => {
    // State
    let tasks = [];
    // 强制使用当前主机地址连接，并开启自动重连
    const socket = io({
        query: { token: AUTH_TOKEN },
        reconnection: true,
        reconnectionAttempts: Infinity,
        reconnectionDelay: 1000
    });

    // Wake Lock Manager
    let wakeLock = null;
    async function requestWakeLock() {
        if ('wakeLock' in navigator) {
            try {
                wakeLock = await navigator.wakeLock.request('screen');
                log('Wake Lock active (Screen will stay on)');
            } catch (err) {
                log(`Wake Lock failed: ${err.name}, ${err.message}`);
            }
        }
    }
    
    async function releaseWakeLock() {
        if (wakeLock !== null) {
            await wakeLock.release();
            wakeLock = null;
        }
    }

    // Lifecycle Management
    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible') {
            log('App foregrounded - syncing...');
            if (!socket.connected) socket.connect();
            fetchTasks(); 
            
            // Re-request wake lock if we are reading
            if (detailView.classList.contains('active')) {
                requestWakeLock();
            }
        } else {
            // Save battery when backgrounded
            releaseWakeLock();
        }
    });

    // Elements
    const elTaskList = document.getElementById('task-list');
    const elConnectionStatus = document.getElementById('connection-status');
    const modalAdd = document.getElementById('modal-add');
    const inputUrl = document.getElementById('input-url');
    const detailView = document.getElementById('detail-view');
    const detailContent = document.getElementById('detail-content');
    const detailTitle = document.getElementById('detail-title');

    // Debug log
    function log(msg) {
        console.log(`[App] ${msg}`);
    }

    // Socket Events
    socket.on('connect', () => {
        log('Connected to server');
        elConnectionStatus.classList.add('connected');
        elConnectionStatus.classList.remove('disconnected');
        fetchTasks();
    });

    socket.on('disconnect', () => {
        log('Disconnected');
        elConnectionStatus.classList.remove('connected');
        elConnectionStatus.classList.add('disconnected');
    });

    socket.on('connect_error', (error) => {
        log(`Connection Error: ${error}`);
    });

    socket.on('task_log', (data) => {
        // 可以在这里处理实时日志，比如显示在详情页顶部
        if (detailView.classList.contains('active') && detailView.dataset.taskId === data.id) {
            // 可选：添加一个小 toast 或者状态栏显示当前正在干什么
            const statusEl = document.getElementById('detail-status-bar');
            if (statusEl) statusEl.textContent = `[${data.timestamp}] ${data.message}`;
        }
    });

    socket.on('task_update', (data) => {
        log(`Task update received: ${data.id} - ${data.status}`);
        
        // Find task and update it
        const taskIndex = tasks.findIndex(t => t.id === data.id);
        if (taskIndex !== -1) {
            tasks[taskIndex] = { ...tasks[taskIndex], ...data };
            renderTask(tasks[taskIndex], true);
            
            // If viewing this task, update detail IMMEDIATELY
            if (detailView.classList.contains('active') && detailView.dataset.taskId === data.id) {
                // 只有当有新内容时才刷新，避免闪烁
                // 这里我们做个简单的优化：只在翻译数量增加时刷新 DOM
                // 或者直接刷新，因为 render 很快
                refreshTaskDetail(data.id);
            }
        } else {
            // New task
            fetchTasks();
        }
    });
    
    socket.on('task_deleted', (data) => {
        const el = document.getElementById(`task-${data.id}`);
        if (el) el.remove();
        tasks = tasks.filter(t => t.id !== data.id);
        if (tasks.length === 0) elTaskList.innerHTML = '<div class="empty-state">No tasks yet. Tap + to start.</div>';
    });

    // API
    async function fetchTasks() {
        // 1. Load from cache first for instant UI
        const cached = localStorage.getItem('cached_tasks_list');
        if (cached) {
            try {
                const cachedTasks = JSON.parse(cached);
                if (Array.isArray(cachedTasks) && tasks.length === 0) {
                    tasks = cachedTasks;
                    renderAllTasks();
                    log('Loaded task list from cache');
                }
            } catch(e) {}
        }

        try {
            const res = await fetch('/api/tasks', {
                headers: { 'Authorization': AUTH_TOKEN }
            });
            tasks = await res.json();
            // Update cache
            localStorage.setItem('cached_tasks_list', JSON.stringify(tasks));
            renderAllTasks();
            
            // Clear offline status if any
            document.body.classList.remove('offline-mode');
        } catch (e) {
            console.error(e);
            log('Offline mode: failed to fetch task list');
            document.body.classList.add('offline-mode');
            // If we have cache, user can still interact
        }
    }

    async function addTask(url) {
        try {
            const res = await fetch('/api/tasks', {
                method: 'POST',
                headers: { 
                    'Authorization': AUTH_TOKEN,
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ url })
            });
            if (res.ok) {
                closeModal();
                inputUrl.value = '';
                fetchTasks();
            } else {
                alert('Failed to add task');
            }
        } catch (e) {
            alert('Error adding task (Offline?)');
        }
    }

    async function getTaskDetail(id) {
        let taskData = null;
        
        // 1. Try cache
        const cacheKey = `cached_task_${id}`;
        const cached = localStorage.getItem(cacheKey);
        if (cached) {
            try {
                taskData = JSON.parse(cached);
            } catch(e) {}
        }

        // 2. Try network
        try {
            const res = await fetch(`/api/tasks/${id}`, {
                headers: { 'Authorization': AUTH_TOKEN }
            });
            if (res.ok) {
                const liveData = await res.json();
                // Update cache
                localStorage.setItem(cacheKey, JSON.stringify(liveData));
                return liveData;
            }
        } catch (e) {
            log(`Offline: serving cached detail for ${id}`);
        }
        
        return taskData; // Return cached if network failed, or null if neither
    }
    
    // Actions
    async function retryTask(id, type) {
        // type: 'extract' or 'translate'
        if (!confirm(`Are you sure you want to retry ${type}? Progress will be reset.`)) return;
        
        try {
            await fetch(`/api/tasks/${id}/retry_${type}`, {
                method: 'POST',
                headers: { 'Authorization': AUTH_TOKEN }
            });
        } catch(e) { alert('Action failed'); }
    }
    
    async function resumeTask(id) {
        try {
            await fetch(`/api/tasks/${id}/resume`, {
                method: 'POST',
                headers: { 'Authorization': AUTH_TOKEN }
            });
        } catch(e) { alert('Action failed'); }
    }
    
    async function deleteTask(id) {
        if (!confirm("Delete this task?")) return;
        try {
            await fetch(`/api/tasks/${id}`, {
                method: 'DELETE',
                headers: { 'Authorization': AUTH_TOKEN }
            });
        } catch(e) { alert('Delete failed'); }
    }

    // UI Rendering
    function renderAllTasks() {
        elTaskList.innerHTML = '';
        if (tasks.length === 0) {
            elTaskList.innerHTML = '<div class="empty-state">No tasks yet. Tap + to start.</div>';
            return;
        }
        tasks.forEach(task => renderTask(task));
    }

    function renderTask(task, updateOnly = false) {
        const existingEl = document.getElementById(`task-${task.id}`);
        
        // 优化进度显示逻辑
        let progressText = '0/0';
        if (task.status === 'extracting') {
            progressText = '提取内容中...';
        } else if (task.total_paragraphs > 0) {
            progressText = `${task.current_paragraph_index || 0} / ${task.total_paragraphs}`;
        }
        
        // 状态文本优化
        const statusMap = {
            'pending': '等待中',
            'extracting': '解析中',
            'translating': '翻译中',
            'completed': '已完成',
            'error': '出错',
            'paused': '已暂停'
        };
        const statusText = statusMap[task.status] || task.status;
        
        // 动态生成菜单项：如果是暂停或出错状态，显示“继续翻译”
        let resumeBtn = '';
        if (task.status === 'paused' || task.status === 'error') {
            resumeBtn = `<button class="menu-item" onclick="handleAction(event, '${task.id}', 'resume')" style="color:var(--accent); font-weight:500;">▶ 继续翻译</button>`;
        }

        const html = `
            <div class="task-header">
                <div class="task-title">${task.title || '获取标题中...'}</div>
                <div class="task-menu-container">
                    <button class="menu-btn" onclick="toggleMenu(event, '${task.id}')">⋮</button>
                    <div id="menu-${task.id}" class="task-menu-dropdown">
                        ${resumeBtn}
                        <button class="menu-item" onclick="handleAction(event, '${task.id}', 'retry_translate')">↻ 重试翻译</button>
                        <button class="menu-item" onclick="handleAction(event, '${task.id}', 'retry_extract')">↻ 重新抓取</button>
                        <div style="height:1px; background:var(--separator); margin:4px 0;"></div>
                        <button class="menu-item danger" onclick="handleAction(event, '${task.id}', 'delete')">🗑️ 删除任务</button>
                    </div>
                </div>
            </div>
            <div class="task-meta">
                <span class="status-badge ${task.status}">${statusText}</span>
                <span class="progress-text">${progressText}</span>
            </div>
            <div class="progress-bar">
                <div class="progress-fill" style="width: ${task.percent || 0}%"></div>
            </div>
        `;

        if (existingEl && updateOnly) {
            // 只更新内容，不重置 DOM 避免菜单关闭（虽然 full innerHTML replace 会导致菜单关闭，这是妥协）
            // 如果菜单打开中，尽量保持
            const isMenuOpen = existingEl.querySelector('.task-menu-dropdown.active');
            existingEl.innerHTML = html;
            if (isMenuOpen) {
                const newMenu = existingEl.querySelector('.task-menu-dropdown');
                if (newMenu) newMenu.classList.add('active');
            }
        } else if (!updateOnly) {
            const el = document.createElement('div');
            el.className = 'task-card';
            el.id = `task-${task.id}`;
            el.innerHTML = html;
            
            // 点击卡片本身跳转详情，注意排除菜单点击
            el.onclick = (e) => {
                if (!e.target.closest('.menu-btn') && !e.target.closest('.task-menu-dropdown')) {
                    openTaskDetail(task.id);
                }
            };
            
            if (existingEl) {
                elTaskList.replaceChild(el, existingEl);
            } else {
                elTaskList.appendChild(el);
            }
        }
    }
    
    // Global handlers for menu
    window.toggleMenu = (e, id) => {
        e.stopPropagation();
        // Close others
        document.querySelectorAll('.task-menu-dropdown').forEach(el => {
            if (el.id !== `menu-${id}`) el.classList.remove('active');
        });
        const menu = document.getElementById(`menu-${id}`);
        if (menu) menu.classList.toggle('active');
    };
    
    window.handleAction = (e, id, action) => {
        e.stopPropagation();
        // Close menu
        const menu = document.getElementById(`menu-${id}`);
        if (menu) menu.classList.remove('active');
        
        if (action === 'delete') deleteTask(id);
        else if (action === 'resume') resumeTask(id);
        else if (action === 'retry_extract') retryTask(id, 'extract');
        else if (action === 'retry_translate') retryTask(id, 'translate');
    };
    
    // Close menus on click outside
    document.addEventListener('click', () => {
        document.querySelectorAll('.task-menu-dropdown').forEach(el => el.classList.remove('active'));
    });

    async function openTaskDetail(taskId) {
        detailView.dataset.taskId = taskId;
        detailView.classList.add('active');
        detailContent.innerHTML = '<div style="text-align:center; padding:20px;">Loading content...</div>';
        
        // Prevent screen sleep while reading
        requestWakeLock();
        
        await refreshTaskDetail(taskId);
    }

    async function refreshTaskDetail(taskId) {
        const task = await getTaskDetail(taskId);
        if (!task) return;

        detailTitle.textContent = task.title;
        
        // Helper to render text or image
        function formatContent(text) {
            if (typeof text === 'string' && text.startsWith('[IMAGE:') && text.endsWith(']')) {
                const url = text.substring(7, text.length - 1).trim();
                return `<div class="image-container" style="text-align:center; margin:15px 0;">
                            <img src="/api/proxy?url=${encodeURIComponent(url)}" 
                                 style="max-width:100%; border-radius:8px; box-shadow:0 2px 8px rgba(0,0,0,0.1);" 
                                 loading="lazy" 
                                 alt="Illustration">
                        </div>`;
            }
            // Preserve newlines
            return `<p>${text.replace(/\n/g, '<br>')}</p>`;
        }

        // Render content
        let contentHtml = '';
        
        const count = Math.max(task.paragraphs.length, task.translations.length);
        
        for (let i = 0; i < count; i++) {
            const source = task.paragraphs[i] || '';
            const trans = task.translations[i] || '';
            
            // 如果是图片，特殊处理：不显示原文/译文对比，只显示图片
            if (source.startsWith('[IMAGE:') && source.endsWith(']')) {
                 contentHtml += formatContent(source);
                 continue;
            }
            
            if (trans) {
                // 已翻译
                contentHtml += `
                    <div class="paragraph translated">
                        ${formatContent(trans)}
                        <details style="margin-top:4px; color:#888; font-size:12px;">
                            <summary>原文</summary>
                            ${formatContent(source)}
                        </details>
                    </div>`;
            } else {
                // 正在翻译
                contentHtml += `
                    <div class="paragraph pending" style="opacity: 0.8; border-left: 3px solid #007aff; padding-left: 10px;">
                        <p style="color: #666;">${source}</p>
                        <div style="font-size: 12px; color: #007aff; margin-top: 4px;">
                            <span class="loading-dots">⚡ 正在翻译中</span>
                        </div>
                    </div>`;
            }
        }
        
        // 记录当前的滚动位置（如果是初次加载，则为 0，否则是用户自己滚动的）
        // 只有当这是第一次加载内容时，我们才尝试恢复位置
        const isFirstLoad = detailContent.innerHTML.includes('Loading content');
        const currentScroll = detailContent.scrollTop;
        
        detailContent.innerHTML = contentHtml;
        
        if (isFirstLoad) {
            // Restore scroll position
            const savedScroll = localStorage.getItem(`scroll_${taskId}`);
            if (savedScroll) {
                setTimeout(() => {
                    detailContent.scrollTop = parseInt(savedScroll);
                }, 50);
            }
        } else {
            // Maintain scroll position during live updates
            // (Only if user hasn't scrolled far away, but generally safer to just keep it)
            // Or actually, if we append content, scrollTop stays same, so usually no action needed.
            // But if we completely replace innerHTML, scroll resets to 0 unless we restore it.
            detailContent.scrollTop = currentScroll;
        }
    }
    
    // Save scroll position
    detailContent.addEventListener('scroll', () => {
        const taskId = detailView.dataset.taskId;
        if (taskId) {
            localStorage.setItem(`scroll_${taskId}`, detailContent.scrollTop);
        }
    });

    // Interaction
    document.getElementById('fab-add').onclick = () => {
        modalAdd.classList.add('active');
        inputUrl.focus();
    };

    document.getElementById('btn-cancel').onclick = closeModal;

    document.getElementById('btn-submit').onclick = () => {
        const url = inputUrl.value.trim();
        if (url) addTask(url);
    };

    document.getElementById('btn-back').onclick = () => {
        detailView.classList.remove('active');
        detailView.dataset.taskId = '';
        releaseWakeLock();
    };

    document.getElementById('btn-refresh-area').onclick = async function() {
        const taskId = detailView.dataset.taskId;
        if (!taskId) return;
        
        // Visual feedback
        const icon = document.getElementById('refresh-icon');
        const statusBar = document.getElementById('detail-status-bar');
        const originalText = statusBar.textContent;
        
        icon.style.transition = 'transform 0.5s ease';
        icon.style.transform = 'rotate(360deg)';
        statusBar.textContent = "Refreshing...";
        
        await refreshTaskDetail(taskId);
        
        // Reset animation
        setTimeout(() => {
            icon.style.transition = 'none';
            icon.style.transform = 'none';
            // Restore status text unless it was updated by socket
            if (statusBar.textContent === "Refreshing...") {
                 statusBar.textContent = originalText;
            }
        }, 500);
    };

    function closeModal() {
        modalAdd.classList.remove('active');
    }
});
