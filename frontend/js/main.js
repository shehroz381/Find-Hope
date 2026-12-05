// ==========================================================================
// Main Client Javascript - Find Hope System
// ==========================================================================

document.addEventListener('DOMContentLoaded', () => {
    // Navbar scroll elevation
    const mainNavbar = document.getElementById('mainNavbar');
    if (mainNavbar) {
        const updateNavbarScroll = () => {
            mainNavbar.classList.toggle('navbar-scrolled', window.scrollY > 12);
        };
        updateNavbarScroll();
        window.addEventListener('scroll', updateNavbarScroll, { passive: true });
    }

    // Auto-dismiss alerts after 6 seconds
    const alerts = document.querySelectorAll('.alert-dismissible');
    alerts.forEach(alert => {
        setTimeout(() => {
            const bsAlert = bootstrap.Alert.getOrCreateInstance(alert);
            if (bsAlert) bsAlert.close();
        }, 6000);
    });

    // Password visibility toggle helper
    document.querySelectorAll('.toggle-password-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            const targetId = btn.getAttribute('data-target');
            const input = document.getElementById(targetId);
            if (input) {
                const isPassword = input.type === 'password';
                input.type = isPassword ? 'text' : 'password';
                const icon = btn.querySelector('i');
                if (icon) {
                    icon.classList.toggle('fa-eye');
                    icon.classList.toggle('fa-eye-slash');
                }
            }
        });
    });

    // Universal image preview helper
    const setupImagePreview = (inputId, previewBoxId, previewImgId) => {
        const input = document.getElementById(inputId);
        const previewBox = document.getElementById(previewBoxId);
        const previewImg = document.getElementById(previewImgId);

        if (input && previewBox && previewImg) {
            input.addEventListener('change', (e) => {
                const file = e.target.files[0];
                if (file) {
                    const reader = new FileReader();
                    reader.onload = (event) => {
                        previewImg.src = event.target.result;
                        previewImg.classList.remove('d-none');
                        const placeholder = previewBox.querySelector('.preview-placeholder');
                        if (placeholder) placeholder.classList.add('d-none');
                    };
                    reader.readAsDataURL(file);
                }
            });
        }
    };

    setupImagePreview('photograph', 'photoPreviewBox', 'photoPreviewImg');
    setupImagePreview('found_photo', 'foundPhotoPreviewBox', 'foundPhotoPreviewImg');
});
