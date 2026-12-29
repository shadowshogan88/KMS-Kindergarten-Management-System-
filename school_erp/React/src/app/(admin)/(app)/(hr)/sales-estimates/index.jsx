import PageBreadcrumb from '@/components/PageBreadcrumb';
import PageMeta from '@/components/PageMeta';
import Estimates from './components/Estimates';
const Index = () => {
  return <>
      <PageMeta title="Estimates" />
      <main>
        <PageBreadcrumb title="Estimates" subtitle="Accounts" />
        <Estimates />
      </main>
    </>;
};
export default Index;