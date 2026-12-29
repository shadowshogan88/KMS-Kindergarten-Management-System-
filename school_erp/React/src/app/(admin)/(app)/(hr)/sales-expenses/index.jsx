import PageBreadcrumb from '@/components/PageBreadcrumb';
import Expenses from './components/Expenses';
import PageMeta from '@/components/PageMeta';
const Index = () => {
  return <>
      <PageMeta title="Expenses" />
      <main>
        <PageBreadcrumb title="Expenses" subtitle="Accounts" />
        <Expenses />
      </main>
    </>;
};
export default Index;