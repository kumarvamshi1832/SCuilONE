import React from "react";

interface PageHeaderProps {
  title: React.ReactNode;
  subtitle?: React.ReactNode;
  badge?: React.ReactNode;
  actions?: React.ReactNode;
  style?: React.CSSProperties;
  id?: string;
}

export const PageHeader: React.FC<PageHeaderProps> = ({
  title,
  subtitle,
  badge,
  actions,
  style,
  id,
}) => {
  return (
    <div id={id} className="agency-page-header" style={style}>
      <div className="agency-page-header-main">
        <div className="agency-page-header-title-row">
          <h1 className="agency-page-header-title">{title}</h1>
          {badge}
        </div>
        {subtitle ? <p className="agency-page-header-subtitle">{subtitle}</p> : null}
      </div>
      {actions ? <div className="agency-page-header-actions">{actions}</div> : null}
    </div>
  );
};

export default PageHeader;
