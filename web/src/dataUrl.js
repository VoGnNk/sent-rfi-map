// Базовий адрес даних (scenes.json, images/, events/, weather/).
// Локально це /data/ із public. Для онлайн-версії задай у збірці VITE_DATA_URL, наприклад
// https://huggingface.co/datasets/<логін>/<репозиторій>/resolve/main/
const env = import.meta.env.VITE_DATA_URL;
export const DATA = env ? (env.endsWith("/") ? env : env + "/") : `${import.meta.env.BASE_URL}data/`;
export const REMOTE = Boolean(env);
