const addImage = document.getElementById('add-image');
const picker = document.getElementById('image-picker');
const body = document.getElementById('body');
const savePost = document.getElementById('save-post');
const errorMessage = document.getElementById('image-error');
let insertionPoint = 0;

addImage.addEventListener('click', () => {
    insertionPoint = body.selectionStart;
    picker.click();
});

body.form.addEventListener('submit', (event) => {
    if (addImage.disabled) event.preventDefault();
});

picker.addEventListener('change', async () => {
    const file = picker.files[0];
    if (!file) return;
    picker.value = '';

    errorMessage.hidden = true;
    if (file.size > 1_000_000) {
        errorMessage.textContent = 'The image must be 1 MB or smaller.';
        errorMessage.hidden = false;
        return;
    }

    addImage.disabled = true;
    savePost.disabled = true;
    body.readOnly = true;
    addImage.textContent = 'Uploading';

    try {
        const extension = file.name.split('.').pop().toLowerCase();
        const url = new URL(addImage.dataset.uploadUrl, window.location.href);
        url.searchParams.set('extension', extension);
        const response = await fetch(url, { method: 'POST', body: file });
        if (!response.ok) {
            const result = await response.json().catch(() => ({}));
            throw new Error(result.error || 'Upload failed. Please try again.');
        }

        const { filename } = await response.json();
        body.setRangeText(`![image](${filename})`, insertionPoint, insertionPoint, 'end');
        body.focus();
    } catch (error) {
        errorMessage.textContent = error.message || 'Upload failed. Please try again.';
        errorMessage.hidden = false;
    } finally {
        body.readOnly = false;
        addImage.disabled = false;
        savePost.disabled = false;
        addImage.textContent = 'Add image';
    }
});
