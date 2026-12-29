import PageBreadcrumb from '@/components/PageBreadcrumb';
import Payments from './components/Payments';
import PageMeta from '@/components/PageMeta';
const Index = () => {
  return <>
      <PageMeta title="Payments" />
      <main>
        <PageBreadcrumb title="Payments" subtitle="Accounts" />
        <Payments />
      </main>
    </>;
};
export default Index;