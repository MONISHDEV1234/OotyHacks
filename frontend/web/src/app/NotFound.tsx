import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { EmptyState } from '@/components/ui/states';

/** Any address the site does not have. */
export default function NotFound() {
  const { t } = useTranslation();
  return (
    <div className="mx-auto max-w-xl pt-16 text-center">
      <h1 className="sr-only">{t('state.notFound')}</h1>
      <EmptyState title={t('state.notFound')} hint={t('state.notFoundHint')} />
      <Link to="/" viewTransition className="btn btn-primary mt-5">{t('state.home')}</Link>
    </div>
  );
}
