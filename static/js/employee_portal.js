(function () {
    var shell = document.body;
    var sidebarToggle = document.getElementById('employeeSidebarCollapse');
    var mobileToggle = document.getElementById('employeeMobileMenu');
    var backdrop = document.getElementById('employeeSidebarBackdrop');
    var themeToggle = document.getElementById('employeeThemeToggle');
    var search = document.getElementById('employeeNavSearch');

    function applyTheme(isDark) {
        shell.classList.toggle('employee-dark-mode', isDark);
        if (themeToggle) {
            themeToggle.innerHTML = isDark
                ? '<i class="far fa-sun"></i>'
                : '<i class="far fa-moon"></i>';
            themeToggle.setAttribute('aria-label', isDark ? 'Switch to light mode' : 'Switch to dark mode');
            themeToggle.setAttribute('aria-pressed', isDark ? 'true' : 'false');
        }
    }

    var savedTheme = window.localStorage.getItem('aei-portal-theme');
    if (savedTheme === null) {
        savedTheme = window.localStorage.getItem('aei-employee-theme');
    }
    applyTheme(savedTheme === 'dark');

    if (window.localStorage.getItem('aei-employee-sidebar') === 'collapsed' &&
        window.matchMedia('(min-width: 992px)').matches) {
        shell.classList.add('sidebar-collapsed');
    }

    if (sidebarToggle) {
        sidebarToggle.addEventListener('click', function () {
            shell.classList.toggle('sidebar-collapsed');
            window.localStorage.setItem(
                'aei-employee-sidebar',
                shell.classList.contains('sidebar-collapsed') ? 'collapsed' : 'expanded'
            );
        });
    }

    function closeMobileSidebar() {
        shell.classList.remove('sidebar-open');
        if (mobileToggle) {
            mobileToggle.setAttribute('aria-expanded', 'false');
        }
    }

    if (mobileToggle) {
        mobileToggle.addEventListener('click', function () {
            var isOpen = shell.classList.toggle('sidebar-open');
            mobileToggle.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
        });
    }

    if (backdrop) {
        backdrop.addEventListener('click', closeMobileSidebar);
    }

    document.querySelectorAll('.employee-navigation a').forEach(function (link) {
        link.addEventListener('click', closeMobileSidebar);
    });

    document.querySelectorAll('.employee-menu-group > summary').forEach(function (summary) {
        summary.addEventListener('click', function () {
            if (shell.classList.contains('sidebar-collapsed') &&
                window.matchMedia('(min-width: 992px)').matches) {
                shell.classList.remove('sidebar-collapsed');
                window.localStorage.setItem('aei-employee-sidebar', 'expanded');
            }
        });
    });

    if (themeToggle) {
        themeToggle.addEventListener('click', function () {
            var isDark = !shell.classList.contains('employee-dark-mode');
            window.localStorage.setItem('aei-employee-theme', isDark ? 'dark' : 'light');
            window.localStorage.setItem('aei-portal-theme', isDark ? 'dark' : 'light');
            applyTheme(isDark);
        });
    }

    if (search) {
        search.addEventListener('input', function () {
            var query = search.value.trim().toLowerCase();
            document.querySelectorAll('.employee-navigation [data-nav-label]').forEach(function (link) {
                var match = !query || link.getAttribute('data-nav-label').toLowerCase().indexOf(query) !== -1;
                link.hidden = !match;
            });
            document.querySelectorAll('.employee-menu-group').forEach(function (group) {
                var visibleLinks = group.querySelectorAll('[data-nav-label]:not([hidden])');
                group.hidden = query.length > 0 && visibleLinks.length === 0;
                if (query && visibleLinks.length) {
                    group.open = true;
                }
            });
        });
    }

    document.addEventListener('keydown', function (event) {
        if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k' && search) {
            event.preventDefault();
            search.focus();
        }
    });

    document.querySelectorAll('.employee-content table[data-employee-table]').forEach(function (table) {
        var body = table.tBodies[0];
        if (!body) {
            return;
        }

        var rows = Array.prototype.slice.call(body.rows).filter(function (row) {
            return !(row.cells.length === 1 && row.cells[0].hasAttribute('colspan'));
        });
        if (rows.length === 0) {
            return;
        }

        var perPage = 8;
        var currentPage = 1;
        var filteredRows = rows.slice();
        var wrapper = table.closest('.table-responsive') || table.parentElement;
        var container = wrapper.parentElement;
        var toolbar = document.createElement('div');
        toolbar.className = 'employee-table-tools';

        var searchBox = document.createElement('label');
        searchBox.className = 'employee-table-search';
        searchBox.innerHTML = '<i class="fas fa-search" aria-hidden="true"></i>';

        var tableSearch = document.createElement('input');
        tableSearch.type = 'search';
        tableSearch.placeholder = 'Search records...';
        tableSearch.setAttribute('aria-label', 'Search table records');
        searchBox.appendChild(tableSearch);

        var count = document.createElement('span');
        count.className = 'employee-table-count';
        toolbar.appendChild(searchBox);
        toolbar.appendChild(count);

        var pagination = document.createElement('div');
        pagination.className = 'employee-table-pagination';

        var pageLabel = document.createElement('span');
        pageLabel.className = 'employee-table-page-label';

        var previous = document.createElement('button');
        previous.type = 'button';
        previous.textContent = 'Previous';
        previous.setAttribute('aria-label', 'Previous table page');

        var next = document.createElement('button');
        next.type = 'button';
        next.textContent = 'Next';
        next.setAttribute('aria-label', 'Next table page');

        pagination.appendChild(pageLabel);
        pagination.appendChild(previous);
        pagination.appendChild(next);
        container.insertBefore(toolbar, wrapper);
        container.insertBefore(pagination, wrapper.nextSibling);

        var noResults = document.createElement('tr');
        noResults.className = 'employee-no-results';
        noResults.hidden = true;
        var noResultsCell = document.createElement('td');
        noResultsCell.colSpan = table.tHead && table.tHead.rows.length
            ? table.tHead.rows[0].cells.length
            : 1;
        noResultsCell.textContent = 'No matching records found.';
        noResults.appendChild(noResultsCell);
        body.appendChild(noResults);

        function renderTable() {
            var pages = Math.max(1, Math.ceil(filteredRows.length / perPage));
            currentPage = Math.min(currentPage, pages);
            var start = (currentPage - 1) * perPage;
            var end = Math.min(start + perPage, filteredRows.length);
            var visibleRows = new Set(filteredRows.slice(start, end));

            rows.forEach(function (row) {
                row.hidden = !visibleRows.has(row);
            });
            noResults.hidden = filteredRows.length !== 0;
            count.textContent = filteredRows.length + ' records';
            pageLabel.textContent = filteredRows.length
                ? (start + 1) + '–' + end + ' of ' + filteredRows.length
                : '0 records';
            previous.disabled = currentPage <= 1;
            next.disabled = currentPage >= pages || filteredRows.length === 0;
            pagination.hidden = filteredRows.length <= perPage;
        }

        tableSearch.addEventListener('input', function () {
            var query = tableSearch.value.trim().toLowerCase();
            filteredRows = rows.filter(function (row) {
                return row.textContent.toLowerCase().indexOf(query) !== -1;
            });
            currentPage = 1;
            renderTable();
        });

        previous.addEventListener('click', function () {
            if (currentPage > 1) {
                currentPage -= 1;
                renderTable();
            }
        });

        next.addEventListener('click', function () {
            if (currentPage < Math.ceil(filteredRows.length / perPage)) {
                currentPage += 1;
                renderTable();
            }
        });

        renderTable();
    });
})();
